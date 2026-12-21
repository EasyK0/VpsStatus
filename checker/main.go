// Command checker checks a list of websites on a schedule, stores every
// result in daily JSON Lines files and serves them over a small JSON API.
package main

import (
	"bufio"
	"crypto/tls"
	"encoding/json"
	"flag"
	"log"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"sync"
	"time"
)

type Target struct {
	Name     string `json:"name"`
	URL      string `json:"url"`
	Interval int    `json:"interval_s"` // seconds between checks, default 60
	Expect   int    `json:"expect"`     // expected HTTP status, default 200
}

type Config struct {
	Listen  string   `json:"listen"`
	DataDir string   `json:"data_dir"`
	WebDir  string   `json:"web_dir"`
	Targets []Target `json:"targets"`
}

type Result struct {
	Time    time.Time `json:"time"`
	Target  string    `json:"target"`
	Up      bool      `json:"up"`
	Status  int       `json:"status,omitempty"`
	MS      int64     `json:"ms"`
	SSLDays *int      `json:"ssl_days,omitempty"`
	Error   string    `json:"error,omitempty"`
}

// check makes one GET request and reports status, time taken and how many
// days the server's TLS certificate is still valid.
func check(client *http.Client, t Target) Result {
	r := Result{Time: time.Now().UTC(), Target: t.Name}
	start := time.Now()
	resp, err := client.Get(t.URL)
	r.MS = time.Since(start).Milliseconds()
	if err != nil {
		r.Error = err.Error()
		return r
	}
	resp.Body.Close()
	r.Status = resp.StatusCode
	expect := t.Expect
	if expect == 0 {
		expect = http.StatusOK
	}
	r.Up = resp.StatusCode == expect
	if resp.TLS != nil && len(resp.TLS.PeerCertificates) > 0 {
		days := int(time.Until(resp.TLS.PeerCertificates[0].NotAfter).Hours() / 24)
		r.SSLDays = &days
	}
	return r
}

// Store keeps the latest result per target and appends every result to
// <data_dir>/YYYY-MM-DD.jsonl (UTC day).
type Store struct {
	dir    string
	mu     sync.Mutex
	latest map[string]Result

	sumMu sync.Mutex
	sumAt time.Time
	sum   map[string][]Day
}

// SummaryCached is Summary of the last 90 days, read from disk at most once a minute:
// every badge asks for it each minute, and reading 90 daily files per request adds up.
func (s *Store) SummaryCached(now time.Time) (map[string][]Day, error) {
	s.sumMu.Lock()
	defer s.sumMu.Unlock()
	if s.sum != nil && now.Sub(s.sumAt) < time.Minute {
		return s.sum, nil
	}
	res, err := s.History("", 90, now)
	if err != nil {
		return nil, err
	}
	s.sum, s.sumAt = Summary(res), now
	return s.sum, nil
}

func (s *Store) Add(r Result) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.latest[r.Target] = r
	f, err := os.OpenFile(filepath.Join(s.dir, r.Time.Format("2006-01-02")+".jsonl"),
		os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	defer f.Close()
	return json.NewEncoder(f).Encode(r)
}

func (s *Store) Latest() []Result {
	s.mu.Lock()
	defer s.mu.Unlock()
	out := make([]Result, 0, len(s.latest))
	for _, r := range s.latest {
		out = append(out, r)
	}
	return out
}

// History returns the results of one target (or all if target is "") from
// the last `days` daily files, oldest first.
func (s *Store) History(target string, days int, now time.Time) ([]Result, error) {
	out := []Result{}
	for d := days - 1; d >= 0; d-- {
		name := now.AddDate(0, 0, -d).Format("2006-01-02") + ".jsonl"
		f, err := os.Open(filepath.Join(s.dir, name))
		if os.IsNotExist(err) {
			continue
		}
		if err != nil {
			return nil, err
		}
		sc := bufio.NewScanner(f)
		for sc.Scan() {
			var r Result
			if json.Unmarshal(sc.Bytes(), &r) == nil && (target == "" || r.Target == target) {
				out = append(out, r)
			}
		}
		f.Close()
	}
	return out, nil
}

// Day is one target's totals for one UTC day.
type Day struct {
	Date   string `json:"date"`
	Checks int    `json:"checks"`
	Up     int    `json:"up"`
	AvgMS  int64  `json:"avg_ms"`
}

// Summary groups results into daily totals per target, oldest day first.
func Summary(results []Result) map[string][]Day {
	out := map[string][]Day{}
	for _, r := range results {
		date := r.Time.Format("2006-01-02")
		days := out[r.Target]
		if len(days) == 0 || days[len(days)-1].Date != date {
			days = append(days, Day{Date: date})
		}
		d := &days[len(days)-1]
		d.Checks++
		d.AvgMS += r.MS // the sum, until the loop below
		if r.Up {
			d.Up++
		}
		out[r.Target] = days
	}
	for _, days := range out {
		for i := range days {
			days[i].AvgMS /= int64(days[i].Checks)
		}
	}
	return out
}

func writeJSON(w http.ResponseWriter, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Access-Control-Allow-Origin", "*") // lets badge.js run on other sites
	json.NewEncoder(w).Encode(v)
}

func routes(s *Store, cfg Config) *http.ServeMux {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /api/status", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, s.Latest())
	})
	mux.HandleFunc("GET /api/history", func(w http.ResponseWriter, r *http.Request) {
		days, err := strconv.Atoi(r.URL.Query().Get("days"))
		if err != nil || days < 1 || days > 90 {
			days = 1
		}
		res, err := s.History(r.URL.Query().Get("target"), days, time.Now().UTC())
		if err != nil {
			http.Error(w, "cannot read history", http.StatusInternalServerError)
			return
		}
		writeJSON(w, res)
	})
	mux.HandleFunc("GET /api/summary", func(w http.ResponseWriter, r *http.Request) {
		sum, err := s.SummaryCached(time.Now().UTC())
		if err != nil {
			http.Error(w, "cannot read history", http.StatusInternalServerError)
			return
		}
		writeJSON(w, sum)
	})
	if cfg.WebDir != "" {
		mux.Handle("GET /", http.FileServer(http.Dir(cfg.WebDir)))
	}
	return mux
}

func loadConfig(path string) (Config, error) {
	cfg := Config{Listen: "127.0.0.1:8795", DataDir: "data"}
	b, err := os.ReadFile(path)
	if err != nil {
		return cfg, err
	}
	err = json.Unmarshal(b, &cfg)
	return cfg, err
}

func main() {
	cfgPath := flag.String("config", "config.json", "path to config file")
	flag.Parse()
	cfg, err := loadConfig(*cfgPath)
	if err != nil {
		log.Fatal(err)
	}
	if err := os.MkdirAll(cfg.DataDir, 0o755); err != nil {
		log.Fatal(err)
	}
	store := &Store{dir: cfg.DataDir, latest: map[string]Result{}}
	client := &http.Client{
		Timeout: 10 * time.Second,
		// Do not follow redirects: a redirect to a login page is not "up".
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
		Transport:     &http.Transport{TLSClientConfig: &tls.Config{MinVersion: tls.VersionTLS12}},
	}
	for _, t := range cfg.Targets {
		go func(t Target) {
			every := time.Minute
			if t.Interval > 0 {
				every = time.Duration(max(t.Interval, 10)) * time.Second
			}
			for {
				if err := store.Add(check(client, t)); err != nil {
					log.Println("save:", err)
				}
				time.Sleep(every)
			}
		}(t)
	}
	log.Printf("checking %d targets, listening on %s", len(cfg.Targets), cfg.Listen)
	log.Fatal(http.ListenAndServe(cfg.Listen, routes(store, cfg)))
}
