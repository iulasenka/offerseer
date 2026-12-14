package main

import (
	"context"
	"time"

	"offerseer/internal/core"
)

const (
	coreStartTimeout = 90 * time.Second // first launch on the Surface can be slow
	coreStopGrace    = 5 * time.Second
)

// App holds the window's state. Its exported methods are callable from the UI (window.go.main.App).
type App struct {
	core *core.Process
}

func NewApp() *App { return &App{core: core.New()} }

func (a *App) startup(_ context.Context) {
	cmd, err := coreCommand()
	if err != nil {
		a.core.Fail(err)
		return
	}
	a.core.Start(cmd)
}

func (a *App) shutdown(_ context.Context) { a.core.Stop(coreStopGrace) }

// CoreConnection gives the UI the core's address and per-launch token, once the core is ready.
func (a *App) CoreConnection() (core.Connection, error) {
	return a.core.WaitReady(coreStartTimeout)
}
