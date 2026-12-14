package core

import (
	"bufio"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

const fakeToken = "abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG"

// TestMain lets the test binary act as a fake core when FAKE_CORE is set.
func TestMain(m *testing.M) {
	switch os.Getenv("FAKE_CORE") {
	case "":
		os.Exit(m.Run())
	case "ready":
		fmt.Println("some log line")
		fmt.Printf("OFFERSEER_READY {\"port\": 45678, \"token\": %q}\n", fakeToken)
		_, _ = bufio.NewReader(os.Stdin).ReadString(0) // until stdin closes
		os.Exit(0)
	case "crash":
		os.Exit(3)
	case "stubborn": // announces, then ignores stdin closing
		fmt.Printf("OFFERSEER_READY {\"port\": 45678, \"token\": %q}\n", fakeToken)
		time.Sleep(time.Hour)
	case "silent":
		time.Sleep(time.Hour)
	}
}

func fake(t *testing.T, mode string) *exec.Cmd {
	t.Helper()
	cmd := exec.Command(os.Args[0])
	cmd.Env = append(os.Environ(), "FAKE_CORE="+mode)
	return cmd
}

func TestParseReady(t *testing.T) {
	conn, ok, err := ParseReady(`OFFERSEER_READY {"port": 51234, "token": "` + fakeToken + `"}`)
	if !ok || err != nil || conn.BaseURL != "http://127.0.0.1:51234" || conn.Token != fakeToken {
		t.Fatalf("got %+v %v %v", conn, ok, err)
	}
	if _, ok, _ := ParseReady("INFO starting"); ok {
		t.Fatal("ordinary line treated as ready line")
	}
	for _, bad := range []string{
		`OFFERSEER_READY not json`,
		`OFFERSEER_READY {"port": 0, "token": "` + fakeToken + `"}`,
		`OFFERSEER_READY {"port": 5000, "token": "short"}`,
	} {
		if _, ok, err := ParseReady(bad); !ok || err == nil {
			t.Errorf("%q: want error", bad)
		}
	}
}

func TestReadyThenStopOnStdinClose(t *testing.T) {
	p := New()
	p.Start(fake(t, "ready"))
	conn, err := p.WaitReady(10 * time.Second)
	if err != nil || conn.BaseURL != "http://127.0.0.1:45678" {
		t.Fatalf("got %+v %v", conn, err)
	}
	start := time.Now()
	p.Stop(5 * time.Second)
	if d := time.Since(start); d > 3*time.Second {
		t.Fatalf("core did not exit on stdin close (took %v)", d)
	}
}

func TestStopKillsAfterGrace(t *testing.T) {
	p := New()
	p.Start(fake(t, "stubborn"))
	if _, err := p.WaitReady(10 * time.Second); err != nil {
		t.Fatal(err)
	}
	start := time.Now()
	p.Stop(300 * time.Millisecond)
	if d := time.Since(start); d > 5*time.Second {
		t.Fatalf("stubborn core not killed (took %v)", d)
	}
}

func TestCrashBeforeReady(t *testing.T) {
	p := New()
	p.Start(fake(t, "crash"))
	if _, err := p.WaitReady(10 * time.Second); err == nil || !strings.Contains(err.Error(), "exited before") {
		t.Fatalf("want exited-before-ready error, got %v", err)
	}
}

func TestTimeout(t *testing.T) {
	p := New()
	p.Start(fake(t, "silent"))
	defer p.Stop(100 * time.Millisecond)
	if _, err := p.WaitReady(200 * time.Millisecond); err == nil || !strings.Contains(err.Error(), "in time") {
		t.Fatalf("want timeout, got %v", err)
	}
}

func TestMissingExecutable(t *testing.T) {
	p := New()
	p.Start(exec.Command(filepath.Join(t.TempDir(), "no-such-core")))
	if _, err := p.WaitReady(time.Second); err == nil {
		t.Fatal("want error")
	}
	p.Stop(time.Second) // must not hang
}

// Runs the real Python core with uv, if available: the same thing `wails dev` does.
func TestRealCore(t *testing.T) {
	if testing.Short() {
		t.Skip("short mode")
	}
	uv, err := exec.LookPath("uv")
	if err != nil {
		t.Skip("uv not installed")
	}
	cmd := exec.Command(uv, "run", "--quiet", "python", "-m", "offerseer_core", "--data-dir", t.TempDir())
	cmd.Dir = filepath.Join("..", "..", "..", "core")
	cmd.Stderr = os.Stderr
	p := New()
	p.Start(cmd)
	conn, err := p.WaitReady(60 * time.Second)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.HasPrefix(conn.BaseURL, "http://127.0.0.1:") || len(conn.Token) < 32 {
		t.Fatalf("bad connection %+v", conn)
	}
	start := time.Now()
	p.Stop(10 * time.Second)
	if d := time.Since(start); d > 8*time.Second {
		t.Fatalf("real core did not exit on stdin close (took %v)", d)
	}
}
