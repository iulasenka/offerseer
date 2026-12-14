// Package core starts the Python core as a child process, waits for it to announce its port and
// per-launch token, and makes sure it stops when the window does.
//
// Protocol (see core/src/offerseer_core/__main__.py):
//   - the core prints one line: OFFERSEER_READY {"port": N, "token": "..."}
//   - we keep its stdin open; closing it (normal exit or crash) tells the core to shut down.
package core

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os/exec"
	"strings"
	"sync"
	"time"
)

const readyPrefix = "OFFERSEER_READY "

// Connection is what the UI needs to call the core. JSON field names match the TypeScript type.
type Connection struct {
	BaseURL string `json:"baseUrl"`
	Token   string `json:"token"`
}

type state int

const (
	starting state = iota
	ready
	failed
)

// Process manages one core child process.
type Process struct {
	mu     sync.Mutex
	cond   *sync.Cond
	state  state
	conn   Connection
	err    error
	cmd    *exec.Cmd
	stdin  io.WriteCloser
	exited chan struct{}
}

func New() *Process {
	p := &Process{exited: make(chan struct{})}
	p.cond = sync.NewCond(&p.mu)
	return p
}

func (p *Process) set(s state, conn Connection, err error) {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.state != starting { // first outcome wins
		return
	}
	p.state, p.conn, p.err = s, conn, err
	p.cond.Broadcast()
}

// Fail records that the core could not even be started (e.g. its executable is missing).
func (p *Process) Fail(err error) {
	p.set(failed, Connection{}, err)
	close(p.exited)
}

// Start launches cmd. Its stdout carries the ready line; stderr should already be set by the caller.
func (p *Process) Start(cmd *exec.Cmd) {
	hideWindow(cmd)
	stdin, err := cmd.StdinPipe()
	if err != nil {
		p.Fail(err)
		return
	}
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		p.Fail(err)
		return
	}
	if err := cmd.Start(); err != nil {
		p.Fail(fmt.Errorf("could not start the OfferSeer core: %w", err))
		return
	}
	p.mu.Lock()
	p.cmd, p.stdin = cmd, stdin
	p.mu.Unlock()

	go func() {
		announced := false
		sc := bufio.NewScanner(stdout)
		for sc.Scan() {
			if announced {
				continue // keep draining so the core never blocks on a full pipe
			}
			conn, ok, err := ParseReady(sc.Text())
			if !ok {
				continue
			}
			announced = true
			if err != nil {
				p.set(failed, Connection{}, err)
			} else {
				p.set(ready, conn, nil)
			}
		}
		_ = cmd.Wait()
		if !announced {
			p.set(failed, Connection{}, errors.New("the OfferSeer core exited before it was ready"))
		}
		close(p.exited)
	}()
}

// ParseReady reads a stdout line. ok is false for any line that is not the ready line.
func ParseReady(line string) (conn Connection, ok bool, err error) {
	payload, found := strings.CutPrefix(strings.TrimSpace(line), readyPrefix)
	if !found {
		return Connection{}, false, nil
	}
	var r struct {
		Port  int    `json:"port"`
		Token string `json:"token"`
	}
	if err := json.Unmarshal([]byte(payload), &r); err != nil {
		return Connection{}, true, fmt.Errorf("bad ready line from core: %w", err)
	}
	if r.Port <= 0 || r.Port > 65535 || len(r.Token) < 32 {
		return Connection{}, true, errors.New("bad ready line from core: missing port or token")
	}
	return Connection{BaseURL: fmt.Sprintf("http://127.0.0.1:%d", r.Port), Token: r.Token}, true, nil
}

// WaitReady blocks until the core is ready, has failed, or timeout passes.
func (p *Process) WaitReady(timeout time.Duration) (Connection, error) {
	timer := time.AfterFunc(timeout, func() {
		p.set(failed, Connection{}, errors.New("the OfferSeer core did not start in time"))
	})
	defer timer.Stop()
	p.mu.Lock()
	defer p.mu.Unlock()
	for p.state == starting {
		p.cond.Wait()
	}
	if p.state == failed {
		return Connection{}, p.err
	}
	return p.conn, nil
}

// Stop closes the core's stdin (it then exits by itself) and kills it if it is still running after grace.
func (p *Process) Stop(grace time.Duration) {
	p.mu.Lock()
	cmd, stdin := p.cmd, p.stdin
	p.stdin = nil
	p.mu.Unlock()
	if stdin != nil {
		_ = stdin.Close()
	}
	if cmd == nil {
		return
	}
	select {
	case <-p.exited:
	case <-time.After(grace):
		_ = cmd.Process.Kill()
		<-p.exited
	}
}
