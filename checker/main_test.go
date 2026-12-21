package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

func TestCheckUpAndSSL(t *testing.T) {
	srv := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {}))
	defer srv.Close()
	r := check(srv.Client(), Target{Name: "a", URL: srv.URL})
	if !r.Up || r.Status != 200 {
		t.Fatalf("want up 200, got %+v", r)
	}
	if r.SSLDays == nil || *r.SSLDays < 1 {
		t.Fatalf("want ssl days, got %v", r.SSLDays)
	}
}

func TestCheckWrongStatusIsDown(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusBadGateway)
	}))
	defer srv.Close()
	r := check(srv.Client(), Target{Name: "a", URL: srv.URL})
	if r.Up || r.Status != 502 || r.SSLDays != nil {
		t.Fatalf("want down 502 without ssl, got %+v", r)
	}
}

func TestCheckExpectedStatus(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusUnauthorized)
	}))
	defer srv.Close()
	if r := check(srv.Client(), Target{Name: "a", URL: srv.URL, Expect: 401}); !r.Up {
		t.Fatalf("401 was expected, got %+v", r)
	}
}

func TestCheckConnectionError(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {}))
	url := srv.URL
	srv.Close()
	r := check(http.DefaultClient, Target{Name: "a", URL: url})
	if r.Up || r.Error == "" {
		t.Fatalf("want error, got %+v", r)
	}
}

func TestSummary(t *testing.T) {
	d1 := time.Date(2026, 12, 10, 10, 0, 0, 0, time.UTC)
	d2 := d1.AddDate(0, 0, 1)
	got := Summary([]Result{
		{Time: d1, Target: "a", Up: true, MS: 100},
		{Time: d1, Target: "a", Up: false, MS: 300},
		{Time: d2, Target: "a", Up: true, MS: 50},
		{Time: d2, Target: "b", Up: true, MS: 10},
	})
	a := got["a"]
	if len(a) != 2 || a[0] != (Day{"2026-12-10", 2, 1, 200}) || a[1] != (Day{"2026-12-11", 1, 1, 50}) {
		t.Fatalf("a: %+v", a)
	}
	if len(got["b"]) != 1 {
		t.Fatalf("b: %+v", got["b"])
	}
}

func TestStoreHistoryAndAPI(t *testing.T) {
	s := &Store{dir: t.TempDir(), latest: map[string]Result{}}
	now := time.Now().UTC()
	for _, r := range []Result{
		{Time: now.AddDate(0, 0, -2), Target: "a", Up: true},
		{Time: now.AddDate(0, 0, -1), Target: "b", Up: false},
		{Time: now, Target: "a", Up: false},
	} {
		if err := s.Add(r); err != nil {
			t.Fatal(err)
		}
	}
	if got, _ := s.History("a", 3, now); len(got) != 2 || !got[0].Up {
		t.Fatalf("history a: %+v", got)
	}
	if got, _ := s.History("", 1, now); len(got) != 1 {
		t.Fatalf("history today: %+v", got)
	}

	mux := routes(s, Config{})
	rec := httptest.NewRecorder()
	mux.ServeHTTP(rec, httptest.NewRequest("GET", "/api/status", nil))
	var latest []Result
	if err := json.Unmarshal(rec.Body.Bytes(), &latest); err != nil || len(latest) != 2 {
		t.Fatalf("status: %s", rec.Body)
	}
	if rec.Header().Get("Access-Control-Allow-Origin") != "*" {
		t.Fatal("missing CORS header")
	}
	rec = httptest.NewRecorder()
	mux.ServeHTTP(rec, httptest.NewRequest("GET", "/api/history?target=a&days=3", nil))
	var hist []Result
	if err := json.Unmarshal(rec.Body.Bytes(), &hist); err != nil || len(hist) != 2 {
		t.Fatalf("history api: %s", rec.Body)
	}

	// The summary is read once and kept for a minute, then read again.
	first, _ := s.SummaryCached(now)
	if err := s.Add(Result{Time: now, Target: "c", Up: true}); err != nil {
		t.Fatal(err)
	}
	if sum, _ := s.SummaryCached(now.Add(30 * time.Second)); len(sum) != len(first) {
		t.Fatalf("summary not cached: %+v", sum)
	}
	if sum, _ := s.SummaryCached(now.Add(61 * time.Second)); len(sum["c"]) != 1 {
		t.Fatalf("summary not refreshed: %+v", sum)
	}
}

func TestSummaryAverageDoesNotDrift(t *testing.T) {
	res := []Result{{Target: "a", MS: 100}}
	for i := 0; i < 99; i++ {
		res = append(res, Result{Target: "a", MS: 109})
	}
	if got := Summary(res)["a"][0].AvgMS; got != 108 {
		t.Fatalf("want average 108, got %d", got)
	}
}
