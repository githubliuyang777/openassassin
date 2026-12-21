package main

import (
	"testing"
	"time"
)

func TestCollectOOMReportsDecimalCount(t *testing.T) {
	orig := readOOMKillCount
	t.Cleanup(func() { readOOMKillCount = orig })
	readOOMKillCount = func() uint64 { return 5 }

	ec := &EventCollector{
		lastOOMCount: 2,
		maxEvents:    100,
		dedupWindow:  5 * time.Minute,
		recentTitles: make(map[string]time.Time),
	}
	ec.CollectOOM()

	events := ec.DrainEvents()
	if len(events) != 1 {
		t.Fatalf("expected 1 event, got %d", len(events))
	}
	if got, want := events[0].Detail, "Out of memory killer invoked 3 time(s)"; got != want {
		t.Fatalf("unexpected detail: got %q, want %q", got, want)
	}
	if got := events[0].Labels["count"]; got != "3" {
		t.Fatalf("unexpected count label: got %q, want %q", got, "3")
	}
}

func TestNewEventCollectorStartsFromCurrentOOMCount(t *testing.T) {
	orig := readOOMKillCount
	t.Cleanup(func() { readOOMKillCount = orig })
	readOOMKillCount = func() uint64 { return 7 }

	ec := NewEventCollector()
	if ec.lastOOMCount != 7 {
		t.Fatalf("expected baseline 7, got %d", ec.lastOOMCount)
	}
	ec.CollectOOM()
	if events := ec.DrainEvents(); len(events) != 0 {
		t.Fatalf("expected no historical OOM events, got %d", len(events))
	}
}
