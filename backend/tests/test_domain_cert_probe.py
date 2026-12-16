import json
import ssl
from datetime import datetime, timedelta, timezone

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from app.models.domain import Domain
from app.services import domain_service, overview_service


def _key():
    return ec.generate_private_key(ec.SECP256R1())


def _name(cn):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def _cert(subject_cn, issuer_cn, issuer_key, subject_key, *, days_before=1, days_after=60, san=None):
    now = datetime.now(timezone.utc)
    builder = (
        x509.CertificateBuilder()
        .subject_name(_name(subject_cn))
        .issuer_name(_name(issuer_cn))
        .public_key(subject_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=days_before))
        .not_valid_after(now + timedelta(days=days_after))
    )
    if san:
        builder = builder.add_extension(
            x509.SubjectAlternativeName([x509.DNSName(name) for name in san]),
            critical=False,
        )
    cert = builder.sign(issuer_key, hashes.SHA256())
    return cert.public_bytes(serialization.Encoding.DER)


@pytest.fixture(scope="module")
def certs():
    root_key = _key()
    inter_key = _key()
    leaf_key = _key()
    return {
        "root": _cert("Test Root", "Test Root", root_key, root_key),
        "intermediate": _cert("Test Intermediate", "Test Root", root_key, inter_key),
        "leaf": _cert("example.com", "Test Intermediate", inter_key, leaf_key, san=["example.com"]),
        "expired": _cert(
            "example.com", "Test Intermediate", inter_key, leaf_key,
            days_before=20, days_after=-1, san=["example.com"],
        ),
        "self_signed": _cert("self.example.com", "self.example.com", leaf_key, leaf_key, san=["self.example.com"]),
    }


def _verify_error(code, message="certificate verify failed"):
    exc = ssl.SSLCertVerificationError(1, f"[SSL: CERTIFICATE_VERIFY_FAILED] {message}")
    exc.verify_code = code
    exc.verify_message = message
    return exc


def _mock_chain(monkeypatch, chain, leaf, strict_error=None):
    calls = []

    def fake(domain, port, strict):
        calls.append(strict)
        if strict and strict_error is not None:
            raise strict_error
        return chain, leaf

    monkeypatch.setattr(domain_service, "_fetch_chain", fake)
    return calls


class TestProbeDomainCert:
    def test_valid_chain(self, monkeypatch, certs):
        calls = _mock_chain(monkeypatch, [certs["leaf"], certs["intermediate"]], certs["leaf"])
        result = domain_service.probe_domain_cert("example.com", 443)

        assert result["ok"] is True
        assert result["ssl_probe_ok"] is True
        assert result["ssl_probe_error"] == ""
        assert result["ssl_chain_valid"] is True
        assert result["ssl_chain_error"] == ""
        assert result["ssl_chain_certs"] == 2
        assert result["ssl_expired"] is False
        assert result["ssl_subject"] == "CN=example.com"
        assert result["ssl_issuer"] == "CN=Test Intermediate"
        assert [item["subject"] for item in result["ssl_chain_info"]] == [
            "CN=example.com", "CN=Test Intermediate",
        ]
        assert calls == [True]

    def test_missing_intermediate(self, monkeypatch, certs):
        calls = _mock_chain(
            monkeypatch,
            [certs["leaf"]],
            certs["leaf"],
            _verify_error(20, "unable to get local issuer certificate"),
        )
        result = domain_service.probe_domain_cert("example.com", 443)

        assert result["ssl_probe_ok"] is True
        assert result["ssl_chain_valid"] is False
        assert "缺少中间证书" in result["ssl_chain_error"]
        assert result["ssl_chain_certs"] == 1
        assert result["ssl_subject"] == "CN=example.com"
        assert result["ssl_not_after"] is not None
        assert calls == [True, False]

    def test_duplicate_leaf_is_invalid(self, monkeypatch, certs):
        _mock_chain(
            monkeypatch,
            [certs["leaf"], certs["leaf"], certs["intermediate"]],
            certs["leaf"],
        )
        result = domain_service.probe_domain_cert("example.com", 443)

        assert result["ssl_chain_valid"] is False
        assert "重复下发叶子证书" in result["ssl_chain_error"]
        assert result["ssl_chain_certs"] == 3

    def test_self_signed(self, monkeypatch, certs):
        _mock_chain(
            monkeypatch,
            [certs["self_signed"]],
            certs["self_signed"],
            _verify_error(18, "self-signed certificate"),
        )
        result = domain_service.probe_domain_cert("self.example.com", 443)

        assert result["ssl_chain_valid"] is False
        assert "自签名" in result["ssl_chain_error"]

    def test_hostname_mismatch(self, monkeypatch, certs):
        _mock_chain(
            monkeypatch,
            [certs["leaf"], certs["intermediate"]],
            certs["leaf"],
            _verify_error(62, "Hostname mismatch"),
        )
        result = domain_service.probe_domain_cert("example.com", 443)

        assert result["ssl_chain_valid"] is False
        assert "域名不匹配" in result["ssl_chain_error"]

    def test_expired_cert(self, monkeypatch, certs):
        _mock_chain(
            monkeypatch,
            [certs["expired"], certs["intermediate"]],
            certs["expired"],
            _verify_error(10, "certificate has expired"),
        )
        result = domain_service.probe_domain_cert("example.com", 443)

        assert result["ssl_probe_ok"] is True
        assert result["ssl_expired"] is True
        assert result["ssl_chain_valid"] is False
        assert "已过期" in result["ssl_chain_error"]

    def test_probe_failure(self, monkeypatch):
        def fake(domain, port, strict):
            raise ConnectionRefusedError()

        monkeypatch.setattr(domain_service, "_fetch_chain", fake)
        result = domain_service.probe_domain_cert("example.com", 443)

        assert result["ok"] is False
        assert result["ssl_probe_ok"] is False
        assert "连接被拒绝" in result["ssl_probe_error"]
        assert result["ssl_subject"] is None
        assert result["ssl_chain_valid"] is None
        assert result["ssl_chain_certs"] == 0
        assert result["ssl_chain_info"] == []
        assert domain_service.check_domain_cert("example.com", 443) is None

    def test_check_domain_cert_keeps_chain_invalid_result(self, monkeypatch, certs):
        _mock_chain(
            monkeypatch,
            [certs["leaf"]],
            certs["leaf"],
            _verify_error(20, "unable to get local issuer certificate"),
        )
        result = domain_service.check_domain_cert("example.com", 443)

        assert result is not None
        assert result["ssl_chain_valid"] is False

    def test_fallback_fetch_failure_is_probe_failure(self, monkeypatch, certs):
        def fake(domain, port, strict):
            if strict:
                raise _verify_error(20, "unable to get local issuer certificate")
            raise ConnectionResetError()

        monkeypatch.setattr(domain_service, "_fetch_chain", fake)
        result = domain_service.probe_domain_cert("example.com", 443)

        assert result["ok"] is False
        assert result["ssl_probe_ok"] is False
        assert "证书链不完整" in result["ssl_probe_error"]
        assert "连接失败" in result["ssl_probe_error"]
        assert result["ssl_subject"] is None
        assert domain_service.check_domain_cert("example.com", 443) is None

    def test_missing_intermediate_without_chain_api(self, monkeypatch, certs):
        _mock_chain(
            monkeypatch,
            [certs["leaf"]],
            certs["leaf"],
            _verify_error(20, "unable to get local issuer certificate"),
        )
        monkeypatch.setattr(domain_service, "_HAS_CHAIN_API", False)
        result = domain_service.probe_domain_cert("example.com", 443)

        assert result["ssl_chain_valid"] is False
        assert "缺少中间证书或根证书不受信任" in result["ssl_chain_error"]
        assert "服务端下发" not in result["ssl_chain_error"]


class TestApplyCertProbe:
    def test_refresh_clears_stale_cert_on_probe_failure(self, db_session, monkeypatch):
        dom = Domain(
            domain="example.com",
            port=443,
            ssl_subject="CN=old",
            ssl_issuer="CN=old ca",
            ssl_not_after=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=30),
            ssl_probe_ok=True,
            ssl_chain_valid=True,
            ssl_chain_certs=2,
            ssl_chain_info='[{"subject": "CN=old"}]',
        )
        db_session.add(dom)
        db_session.commit()

        monkeypatch.setattr(
            domain_service,
            "probe_domain_cert",
            lambda domain, port: domain_service._probe_failed(
                datetime.now(timezone.utc).replace(tzinfo=None), "连接被拒绝",
            ),
        )
        domain_service.refresh_domain(db_session, dom.id)
        db_session.refresh(dom)

        assert dom.ssl_probe_ok is False
        assert "连接被拒绝" in dom.ssl_probe_error
        assert dom.ssl_subject is None
        assert dom.ssl_issuer is None
        assert dom.ssl_not_after is None
        assert dom.ssl_chain_valid is None
        assert dom.ssl_chain_certs == 0
        assert dom.ssl_chain_info == "[]"
        data = domain_service.domain_dict(dom)
        assert data["ssl_probe_ok"] is False
        assert data["ssl_chain_info"] == []

    def test_refresh_writes_chain_fields(self, db_session, monkeypatch):
        dom = Domain(domain="example.com", port=443)
        db_session.add(dom)
        db_session.commit()
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        info = {
            "ok": True,
            "ssl_probe_ok": True,
            "ssl_probe_error": "",
            "ssl_subject": "CN=example.com",
            "ssl_issuer": "CN=Test Intermediate",
            "ssl_not_before": now - timedelta(days=1),
            "ssl_not_after": now + timedelta(days=60),
            "ssl_expired": False,
            "ssl_chain_valid": True,
            "ssl_chain_error": "",
            "ssl_chain_certs": 2,
            "ssl_chain_info": [
                {"subject": "CN=example.com", "issuer": "CN=Test Intermediate"},
                {"subject": "CN=Test Intermediate", "issuer": "CN=Test Root"},
            ],
            "last_checked_at": now,
        }
        monkeypatch.setattr(domain_service, "probe_domain_cert", lambda domain, port: info)
        domain_service.refresh_domain(db_session, dom.id)
        db_session.refresh(dom)

        assert dom.ssl_probe_ok is True
        assert dom.ssl_chain_valid is True
        assert dom.ssl_chain_certs == 2
        assert json.loads(dom.ssl_chain_info)[0]["subject"] == "CN=example.com"
        data = domain_service.domain_dict(dom)
        assert data["ssl_chain_valid"] is True
        assert data["ssl_chain_info"] == info["ssl_chain_info"]
        assert data["ssl_chain_certs"] == 2

    def test_legacy_info_defaults_probe_ok(self, db_session):
        dom = Domain(domain="legacy.example.com", port=443)
        db_session.add(dom)
        domain_service.apply_cert_probe(dom, {
            "ssl_subject": "CN=legacy.example.com",
            "ssl_issuer": "CN=Old CA",
            "ssl_not_before": None,
            "ssl_not_after": None,
            "ssl_expired": False,
            "last_checked_at": None,
        })
        assert dom.ssl_probe_ok is True
        assert dom.ssl_chain_valid is None
        assert dom.ssl_chain_info == "[]"

    def test_long_chain_info_is_not_truncated(self, db_session):
        dom = Domain(domain="long-chain.example.com", port=443)
        db_session.add(dom)
        chain_info = [
            {"subject": f"CN={'a' * 250}-{i}", "issuer": f"CN={'b' * 250}-{i}"}
            for i in range(10)
        ]
        domain_service.apply_cert_probe(dom, {
            "ssl_probe_ok": True,
            "ssl_chain_valid": True,
            "ssl_chain_error": "",
            "ssl_chain_certs": 10,
            "ssl_chain_info": chain_info,
            "last_checked_at": None,
        })
        db_session.commit()
        db_session.refresh(dom)

        data = domain_service.domain_dict(dom)
        assert len(data["ssl_chain_info"]) == 10
        assert data["ssl_chain_info"][0]["subject"] == chain_info[0]["subject"]
        assert data["ssl_chain_info"][-1]["issuer"] == chain_info[-1]["issuer"]


class TestMonitorOverview:
    def test_counts_failed_and_chain_invalid(self, db_session):
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        db_session.add_all([
            Domain(domain="ok.example.com", ssl_not_after=now + timedelta(days=90), ssl_chain_valid=True),
            Domain(domain="chain.example.com", ssl_not_after=now + timedelta(days=90), ssl_chain_valid=False),
            Domain(domain="failed.example.com", ssl_probe_ok=False),
            Domain(domain="expired.example.com", ssl_not_after=now - timedelta(days=1), ssl_expired=True, ssl_chain_valid=True),
            Domain(domain="expiring.example.com", ssl_not_after=now + timedelta(days=2), ssl_chain_valid=True),
        ])
        db_session.commit()

        data = overview_service.get_monitor_summary(db_session)["domain_certs"]
        assert data["total"] == 5
        assert data["valid"] == 1
        assert data["chain_invalid"] == 1
        assert data["failed"] == 1
        assert data["expired"] == 1
        assert data["expiring"] == 1
