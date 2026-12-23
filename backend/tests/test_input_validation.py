"""Input format validation coverage for user-supplied fields."""
import pytest

from app.models.baota_panel import BaotaPanel
from app.models.site_monitor import SiteMonitor
from app.schemas.auth import (
    MfaRecoveryRequest,
    MfaVerifyRequest,
    ResetPasswordRequest,
)
from app.schemas.domain import DomainCreate
from app.schemas.script import ScriptExecuteRequest
from app.schemas.vulnerability import ComponentCreate
from app.services import (
    baota_service,
    domain_service,
    domain_whois_service,
    site_monitor_service,
)
from app.schemas import validators as v


class TestValidatorPrimitives:
    def test_name_trims_and_rejects_controls(self):
        assert v.clean_name("  生产 Web 服务器  ") == "生产 Web 服务器"
        for bad in ("", "   ", "a\nb", "a\x00b", "a\u200bb", "x" * 129):
            with pytest.raises(ValueError):
                v.clean_name(bad)

    def test_host_formats(self):
        assert v.clean_host(" 192.168.1.1 ") == "192.168.1.1"
        assert v.clean_host("2001:DB8::1") == "2001:db8::1"
        assert v.clean_host("Example.COM") == "example.com"
        assert v.clean_host("localhost") == "localhost"
        for bad in (
            "https://example.com",
            "example.com/path",
            "example.com:22",
            "exa mple.com",
            "999.999.999.999",
            "bad_host.com",
            "-bad.example.com",
            "",
        ):
            with pytest.raises(ValueError, match="主机地址"):
                v.clean_host(bad)

    def test_domain_normalizes_and_rejects_spaces(self):
        assert v.clean_domain("  Example.COM ") == "example.com"
        for bad in ("exa mple.com", "localhost", "example..com", ".example.com", "a b.com"):
            with pytest.raises(ValueError):
                v.clean_domain(bad)

    def test_parse_host_port(self):
        assert v.parse_host_port("1.2.3.4:443") == ("1.2.3.4", 443)
        assert v.parse_host_port("example.com", default_port=80) == ("example.com", 80)
        assert v.parse_host_port("[2001:db8::1]:8443") == ("2001:db8::1", 8443)
        assert v.parse_host_port("2001:db8::1", default_port=80) == ("2001:db8::1", 80)
        for bad in (
            "example.com:abc",
            "example.com:0",
            "example.com:65536",
            "example.com /x",
            "https://example.com",
            "example.com:80/path",
            "[::1",
            "host:",
        ):
            with pytest.raises(ValueError):
                v.parse_host_port(bad, default_port=80)

    def test_monitor_target(self):
        assert v.clean_monitor_target("  https://example.com/a?x=1  ", "http") == (
            "https://example.com/a?x=1"
        )
        assert v.clean_monitor_target(" 1.2.3.4:80 ", "tcp") == "1.2.3.4:80"
        assert v.clean_monitor_target("example.com", "tcp") == "example.com"
        assert v.clean_monitor_target("[::1]:443", "tcp") == "[::1]:443"
        for target in (
            "https://example.com/a b",
            "ftp://example.com",
            "https://user:pass@example.com",
            "example.com",
            "http://example.com:99999",
        ):
            with pytest.raises(ValueError):
                v.clean_monitor_target(target, "http")
        for target in ("1.2.3.4:abc", "1.2.3.4:0", "https://example.com", "exa mple.com:80", "host:80/path"):
            with pytest.raises(ValueError):
                v.clean_monitor_target(target, "tcp")

    def test_status_codes(self):
        assert v.clean_status_codes(" 200, 301,200 ") == "200,301"
        for bad in ("", "200,,301", "200,abc", "99", "600", "2000", "200\n301"):
            with pytest.raises(ValueError):
                v.clean_status_codes(bad)

    def test_url_email_env_repo_dingtalk(self):
        assert v.clean_url(" https://example.com/path ") == "https://example.com/path"
        for bad in ("https://example.com/a b", "ftp://example.com", "https://example.com:0", "http://[::1"):
            with pytest.raises(ValueError):
                v.clean_url(bad)

        assert v.clean_email(" user@example.com ") == "user@example.com"
        for bad in ("not-an-email", "a@b", "a b@example.com", "a@b.com\nBcc: x@y.com"):
            with pytest.raises(ValueError):
                v.clean_email(bad)

        assert v.clean_env_key(" API_TOKEN ") == "API_TOKEN"
        for bad in ("1TOKEN", "API TOKEN", "API=TOKEN", ""):
            with pytest.raises(ValueError):
                v.clean_env_key(bad)
        assert v.clean_env_vars({"A": "hello world\nline2"}) == {"A": "hello world\nline2"}
        for bad in ({"1A": "x"}, {"A": 123}, {"A": "x\x00y"}, "x"):
            with pytest.raises(ValueError):
                v.clean_env_vars(bad)

        assert v.parse_repo_url("https://github.com/Nginx/nginx.git/") == (
            "https://github.com/Nginx/nginx",
            "Nginx",
            "nginx",
        )
        for bad in (
            "http://github.com/a/b",
            "https://github.com/a/b?x=1",
            "https://gitlab.com/a/b",
            "https://github.com/a/b c",
            "https://github.com/a",
        ):
            with pytest.raises(ValueError):
                v.parse_repo_url(bad)

        assert v.clean_dingtalk_webhook(
            " https://oapi.dingtalk.com/robot/send?access_token=abc "
        ) == "https://oapi.dingtalk.com/robot/send?access_token=abc"
        for bad in (
            "http://oapi.dingtalk.com/robot/send?access_token=abc",
            "https://oapi.dingtalk.com/robot/send",
            "https://oapi.dingtalk.com/robot/send?access_token=a b",
            "https://example.com/robot/send?access_token=abc",
        ):
            with pytest.raises(ValueError):
                v.clean_dingtalk_webhook(bad)
        assert v.clean_dingtalk_secret(" SEC" + "a" * 64 + " ") == "SEC" + "a" * 64
        with pytest.raises(ValueError):
            v.clean_dingtalk_secret("SEC123")

    def test_passwords_and_codes(self):
        assert v.clean_password("secret1") == "secret1"
        for bad in ("12345", "   ", "密码12", "密" * 25, "a" * 73):
            with pytest.raises(ValueError):
                v.clean_password(bad)
        assert v.clean_digits6(" 123456 ") == "123456"
        with pytest.raises(ValueError):
            v.clean_digits6("12ab56")
        assert v.clean_recovery_code(" abcd-efgh-ij ") == "ABCD-EFGH-IJ"
        with pytest.raises(ValueError):
            v.clean_recovery_code("BAD")
        with pytest.raises(ValueError):
            ScriptExecuteRequest(credential_ids=[0])
        assert ScriptExecuteRequest(credential_ids=[2, 2, 3]).credential_ids == [2, 3]


class TestSiteMonitorValidationAPI:
    def test_rejects_internal_space_and_hides_input(self, client, auth_headers):
        target = "https://example.com/a b?token=leak-me"
        resp = client.post(
            "/api/v1/site-monitors",
            json={"name": "site", "target": target, "monitor_type": "http"},
            headers=auth_headers,
        )
        assert resp.status_code == 422
        body = resp.json()
        assert isinstance(body["detail"], str)
        assert "目标地址" in body["detail"]
        assert "leak-me" not in resp.text

    def test_trims_outer_whitespace(self, client, auth_headers):
        resp = client.post(
            "/api/v1/site-monitors",
            json={"name": " 站点 ", "target": "  https://example.com/  ", "monitor_type": "http"},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "站点"
        assert data["target"] == "https://example.com/"

    @pytest.mark.parametrize("payload", [
        {"name": "s", "target": "example.com", "monitor_type": "http"},
        {"name": "s", "target": "https://example.com", "monitor_type": "udp"},
        {"name": "s", "target": "https://example.com", "http_method": "DELETE"},
        {"name": "s", "target": "https://example.com", "expected_status_codes": "200,abc"},
        {"name": "s", "target": "example.com:abc", "monitor_type": "tcp"},
        {"name": "s", "target": "example.com:70000", "monitor_type": "tcp"},
        {"name": "s", "target": "https://example.com", "timeout": 0},
        {"name": "s", "target": "https://example.com", "check_interval": 99999},
        {"name": " ", "target": "https://example.com"},
    ])
    def test_create_invalid(self, client, auth_headers, payload):
        assert client.post("/api/v1/site-monitors", json=payload, headers=auth_headers).status_code == 422

    def test_update_bounds_and_cross_field(self, client, auth_headers):
        created = client.post(
            "/api/v1/site-monitors",
            json={"name": "s", "target": "https://example.com", "monitor_type": "http"},
            headers=auth_headers,
        )
        mid = created.json()["id"]
        assert client.put(f"/api/v1/site-monitors/{mid}", json={"timeout": 0}, headers=auth_headers).status_code == 422
        assert client.put(f"/api/v1/site-monitors/{mid}", json={"check_interval": 10}, headers=auth_headers).status_code == 422
        assert client.put(
            f"/api/v1/site-monitors/{mid}",
            json={"target": "example.com:80", "monitor_type": "http"},
            headers=auth_headers,
        ).status_code == 422
        resp = client.put(
            f"/api/v1/site-monitors/{mid}",
            json={"target": " example.com:80 ", "monitor_type": "tcp"},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["target"] == "example.com:80"

    def test_legacy_invalid_row_can_rename_and_probe_safely(self, client, auth_headers, db_session):
        row = SiteMonitor(name="legacy", target="https://example.com/a b", monitor_type="http")
        db_session.add(row)
        db_session.commit()
        db_session.refresh(row)
        resp = client.put(
            f"/api/v1/site-monitors/{row.id}", json={"name": "renamed"}, headers=auth_headers
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "renamed"

        bad_tcp = SiteMonitor(name="bad-tcp", target="example.com:abc", monitor_type="tcp")
        ok, _, _, err = site_monitor_service._probe_tcp(bad_tcp)
        assert ok is False
        assert "端口" in err

        bad_codes = SiteMonitor(
            name="bad-codes", target="https://example.com", monitor_type="http",
            expected_status_codes="abc",
        )
        ok, _, _, err = site_monitor_service._probe_http(bad_codes)
        assert ok is False
        assert "状态码" in err


class TestOtherInputValidationAPI:
    def test_host_and_network(self, client, auth_headers):
        bad_hosts = [
            {"name": "h", "hostname": "https://example.com", "username": "root"},
            {"name": "h", "hostname": "exa mple.com", "username": "root"},
            {"name": "h", "hostname": "1.2.3.4", "port": 70000, "username": "root"},
            {"name": "h", "hostname": "1.2.3.4", "username": "ro ot"},
            {"name": "h", "hostname": "1.2.3.4", "username": "root", "description": "a\nb"},
        ]
        for payload in bad_hosts:
            assert client.post("/api/v1/hosts", json=payload, headers=auth_headers).status_code == 422

        ok = client.post(
            "/api/v1/hosts",
            json={"name": "h", "hostname": " Example.COM ", "username": "root"},
            headers=auth_headers,
        )
        assert ok.status_code == 201
        assert ok.json()["hostname"] == "example.com"
        assert client.put(
            f"/api/v1/hosts/{ok.json()['id']}", json={"port": 0}, headers=auth_headers
        ).status_code == 422

        resp = client.post(
            "/api/v1/network/test",
            json={"host": "exa mple.com", "port": 80},
            headers=auth_headers,
        )
        assert resp.status_code == 422
        assert client.post(
            "/api/v1/network/test",
            json={"host": "http://example.com", "port": 80},
            headers=auth_headers,
        ).status_code == 422

    def test_scripts(self, client, auth_headers):
        base = {"name": "s", "type": "shell", "content": "echo hi"}
        for bad in (
            {**base, "type": "ruby"},
            {**base, "timeout": 0},
            {**base, "content": "  \n "},
            {**base, "env_vars": {"1BAD": "x"}},
            {**base, "env_vars": {"GOOD": 123}},
            {**base, "description": "a\nb"},
        ):
            assert client.post("/api/v1/scripts", json=bad, headers=auth_headers).status_code == 422

        content = "  echo hi\n\tindented\n"
        created = client.post(
            "/api/v1/scripts",
            json={"name": " 脚本 ", "type": "shell", "content": content, "env_vars": {" A_B ": "v"}},
            headers=auth_headers,
        )
        assert created.status_code == 201
        data = created.json()
        assert data["name"] == "脚本"
        assert data["content"] == content
        assert data["env_vars"] == {"A_B": "v"}
        assert client.post(
            f"/api/v1/scripts/{data['id']}/execute",
            json={"credential_ids": [-1]},
            headers=auth_headers,
        ).status_code == 422

    def test_credentials(self, client, auth_headers):
        base = {"name": "k", "key": "API_TOKEN", "value": "secret"}
        for bad in (
            {**base, "key": "API TOKEN"},
            {**base, "key": "1TOKEN"},
            {**base, "value": "   \n"},
            {**base, "value": "leak-me\x00"},
            {**base, "type": "unknown"},
            {**base, "description": "a\nb"},
        ):
            resp = client.post("/api/v1/credentials", json=bad, headers=auth_headers)
            assert resp.status_code == 422
            assert "leak-me" not in resp.text

        secret = "  line1\nline2  "
        created = client.post(
            "/api/v1/credentials",
            json={**base, "name": " 名称 ", "value": secret, "type": "generic"},
            headers=auth_headers,
        )
        assert created.status_code == 201
        assert created.json()["name"] == "名称"
        revealed = client.get(
            f"/api/v1/credentials/{created.json()['id']}", headers=auth_headers
        )
        assert revealed.json()["value"] == secret

    def test_domains_and_whois(self, client, auth_headers, db_session, monkeypatch):
        monkeypatch.setattr(domain_service, "_update_cert", lambda db, dom: None)
        monkeypatch.setattr(domain_whois_service, "_update_whois", lambda db, dom: None)

        for bad_domain in ("exa mple.com", "localhost", "a..b.com"):
            assert client.post(
                "/api/v1/domains", json={"domain": bad_domain}, headers=auth_headers
            ).status_code == 422
            assert client.post(
                "/api/v1/whois-domains", json={"domain": bad_domain}, headers=auth_headers
            ).status_code == 422
        assert client.post(
            "/api/v1/domains", json={"domain": "example.com", "port": 0}, headers=auth_headers
        ).status_code == 422

        created = client.post(
            "/api/v1/domains", json={"domain": " Example.COM ", "port": 443}, headers=auth_headers
        )
        assert created.status_code == 201
        assert created.json()["domain"] == "example.com"
        assert DomainCreate(domain=" TEST.Example.com ").domain == "test.example.com"

        imported = client.post(
            "/api/v1/domains/batch-import",
            json={"domains": [" Second.Example.com ", "bad domain", "third.example.com:0", "fourth.example.com:8443"]},
            headers=auth_headers,
        )
        assert imported.status_code == 200
        result = imported.json()["result"]
        assert result["added"] == 2
        assert result["invalid"] == 2

        assert client.post(
            "/api/v1/whois-domains", json={"domain": " WHOIS.Example.com "}, headers=auth_headers
        ).json()["domain"] == "whois.example.com"
        whois_import = client.post(
            "/api/v1/whois-domains/batch-import",
            json={"domains": ["one.example.com", "bad domain", "two.example.com:99999"]},
            headers=auth_headers,
        )
        assert whois_import.json()["result"] == {"added": 1, "skipped": 0, "invalid": 2}

    def test_baota_panel_and_provider_config(self, client, auth_headers, db_session):
        for bad_url in (
            "https://p.example.com /x",
            "https://p.example.com:99999",
            "https://p.example.com?x=1",
            "https://user:pass@p.example.com",
            "ftp://p.example.com",
        ):
            resp = client.post(
                "/api/v1/baota/panels",
                json={"name": "p", "panel_url": bad_url, "api_key": "k"},
                headers=auth_headers,
            )
            assert resp.status_code == 422
        assert client.post(
            "/api/v1/baota/panels",
            json={"name": "p", "panel_url": "https://p.example.com", "api_key": "bad key"},
            headers=auth_headers,
        ).status_code == 422

        created = client.post(
            "/api/v1/baota/panels",
            json={"name": " 面板 ", "panel_url": " https://p.example.com:8443/ ", "api_key": " key "},
            headers=auth_headers,
        )
        assert created.status_code == 201
        data = created.json()
        assert data["name"] == "面板"
        assert data["panel_url"] == "https://p.example.com:8443"
        assert "key" not in data

        panel = db_session.get(BaotaPanel, data["id"])
        assert panel is not None
        with pytest.raises(ValueError, match="非法控制字符"):
            baota_service.validate_domain_config(db_session, {
                "panel_id": panel.id, "site_name": "example.com\nX",
            })
        with pytest.raises(ValueError, match="非法控制字符"):
            baota_service.validate_domain_config(db_session, {
                "panel_id": panel.id, "site_path": "/www/\nX",
            })

    def test_subscriptions(self, client, auth_headers):
        for bad in (
            "https://github.com/nginx/nginx x",
            "http://github.com/nginx/nginx",
            "https://github.com/nginx",
            "https://gitlab.com/nginx/nginx",
        ):
            assert client.post(
                "/api/v1/subscriptions",
                json={"name": "n", "repo_url": bad},
                headers=auth_headers,
            ).status_code == 422
        assert client.post(
            "/api/v1/subscriptions/lookup",
            json={"repo_url": "https://github.com/bad repo/x"},
            headers=auth_headers,
        ).status_code == 422
        assert client.post(
            "/api/v1/subscriptions",
            json={"name": "n", "repo_url": "https://github.com/a/b", "repo_platform": "gitlab"},
            headers=auth_headers,
        ).status_code == 422

        created = client.post(
            "/api/v1/subscriptions",
            json={"name": " nginx ", "repo_url": " https://github.com/Nginx/nginx.git/ "},
            headers=auth_headers,
        )
        assert created.status_code == 201
        data = created.json()
        assert data["name"] == "nginx"
        assert data["repo_url"] == "https://github.com/Nginx/nginx"
        assert data["repo_owner"] == "Nginx"
        assert data["repo_name"] == "nginx"
        assert data["repo_platform"] == "github"

    def test_notifications_and_dingtalk(self, client, auth_headers):
        group = client.post(
            "/api/v1/notification-groups", json={"name": " 运维组 "}, headers=auth_headers
        )
        assert group.status_code == 201
        group_id = group.json()["id"]
        assert group.json()["name"] == "运维组"
        assert client.post(
            "/api/v1/notification-groups", json={"name": "a\nb"}, headers=auth_headers
        ).status_code == 422

        for payload in (
            {"name": "u", "channel_type": "email", "address": "not-an-email", "group_id": group_id},
            {"name": "u", "channel_type": "email", "address": "a@b.com\nBcc: x@y.com", "group_id": group_id},
            {"name": "u", "channel_type": "dingtalk", "address": "12345", "group_id": group_id},
            {"name": "u", "channel_type": "sms", "address": "13800138000", "group_id": group_id},
            {"name": " ", "channel_type": "email", "address": "a@example.com", "group_id": group_id},
        ):
            assert client.post(
                "/api/v1/notification-recipients", json=payload, headers=auth_headers
            ).status_code == 422

        recipient = client.post(
            "/api/v1/notification-recipients",
            json={"name": " 张三 ", "channel_type": "email", "address": " a@example.com ", "group_id": group_id},
            headers=auth_headers,
        )
        assert recipient.status_code == 201
        rid = recipient.json()["id"]
        assert recipient.json()["name"] == "张三"
        assert recipient.json()["address"] == "a@example.com"

        # Partial update validates the effective channel/address pair.
        assert client.put(
            f"/api/v1/notification-recipients/{rid}",
            json={"channel_type": "dingtalk"},
            headers=auth_headers,
        ).status_code == 422
        ok = client.put(
            f"/api/v1/notification-recipients/{rid}",
            json={"channel_type": "dingtalk", "address": " 13800138000 "},
            headers=auth_headers,
        )
        assert ok.status_code == 200
        assert ok.json()["address"] == "13800138000"

        webhook = "https://oapi.dingtalk.com/robot/send?access_token=abc123"
        for payload in (
            {"webhook_url": "http://oapi.dingtalk.com/robot/send?access_token=abc"},
            {"webhook_url": webhook + " bad"},
            {"webhook_url": "https://oapi.dingtalk.com/robot/send"},
            {"webhook_url": webhook, "secret": "SEC123"},
        ):
            assert client.put(
                "/api/v1/dingtalk/config", json=payload, headers=auth_headers
            ).status_code == 422
        saved = client.put(
            "/api/v1/dingtalk/config",
            json={"webhook_url": " " + webhook + " ", "secret": "SEC" + "a" * 64, "is_enabled": True},
            headers=auth_headers,
        )
        assert saved.status_code == 200
        assert saved.json()["webhook_url"] == webhook

    def test_vulnerability_notepad_auth(self, client, auth_headers):
        for payload in (
            {"component_key": "redis", "version": "1.0 beta"},
            {"component_key": "redis", "version": "  "},
            {"component_key": "redis", "version": "1.2.3", "package_name": "bad package"},
        ):
            assert client.post(
                "/api/v1/vulnerabilities/components", json=payload, headers=auth_headers
            ).status_code == 422
        assert ComponentCreate(component_key="redis", version=" 1.2.3 ").version == "1.2.3"
        assert ComponentCreate(component_key="nginx", version="v1.2.3-ee").version == "v1.2.3-ee"

        for payload in (
            {"title": " ", "content": "x"},
            {"title": "a\nb", "content": "x"},
            {"title": "ok", "content": "bad\x00content"},
        ):
            assert client.post("/api/v1/notepads", json=payload, headers=auth_headers).status_code == 422
        note = client.post(
            "/api/v1/notepads", json={"title": " 标题 ", "content": "  a\nb  "}, headers=auth_headers
        )
        assert note.status_code == 201
        assert note.json()["title"] == "标题"
        assert note.json()["content"] == "  a\nb  "

        login = client.post("/api/v1/auth/login", json={"username": " admin ", "password": "admin"})
        assert login.status_code == 200
        assert client.post(
            "/api/v1/auth/login", json={"username": "a\nb", "password": "admin"}
        ).status_code == 422

        for bad_email in ("not-an-email", "a@b", "a b@example.com"):
            assert client.put(
                "/api/v1/auth/me/email", json={"email": bad_email}, headers=auth_headers
            ).status_code == 422
        updated = client.put(
            "/api/v1/auth/me/email", json={"email": " Admin@Test.com "}, headers=auth_headers
        )
        assert updated.status_code == 200
        assert updated.json()["email"] == "Admin@Test.com"

        for bad_password in ("12345", "   ", "a" * 73):
            assert client.put(
                "/api/v1/auth/password",
                json={"old_password": "admin", "new_password": bad_password},
                headers=auth_headers,
            ).status_code == 422
        with pytest.raises(ValueError):
            ResetPasswordRequest(email="not-an-email", code="123456", new_password="newpass123")
        with pytest.raises(ValueError):
            MfaVerifyRequest(totp_code="12ab56")
        with pytest.raises(ValueError):
            MfaRecoveryRequest(recovery_code="bad")
        assert MfaVerifyRequest(totp_code=" 123456 ").totp_code == "123456"
        assert MfaRecoveryRequest(recovery_code=" abcd-efgh-ij ").recovery_code == "ABCD-EFGH-IJ"
