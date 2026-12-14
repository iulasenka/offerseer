package main

import (
	"context"
	"errors"
	"net/url"
	"os"
	"time"

	"github.com/wailsapp/wails/v2/pkg/runtime"

	"offerseer/internal/core"
)

const (
	coreStartTimeout = 90 * time.Second // first launch on the Surface can be slow
	coreStopGrace    = 5 * time.Second
)

// App holds the window's state. Its exported methods are callable from the UI (window.go.main.App).
type App struct {
	ctx  context.Context
	core *core.Process
}

func NewApp() *App { return &App{core: core.New()} }

func (a *App) startup(ctx context.Context) {
	a.ctx = ctx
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

// SaveTextFile asks where to save (native dialog) and writes content there, readable only by you.
// Returns the chosen path, or "" if you cancelled.
func (a *App) SaveTextFile(defaultName, content string) (string, error) {
	path, err := runtime.SaveFileDialog(a.ctx, runtime.SaveDialogOptions{
		Title:           "Save as",
		DefaultFilename: defaultName,
		Filters:         []runtime.FileFilter{{DisplayName: "CSV files (*.csv)", Pattern: "*.csv"}},
	})
	if err != nil || path == "" {
		return "", err
	}
	if err := os.WriteFile(path, []byte(content), 0o600); err != nil {
		return "", err
	}
	return path, nil
}

// Pages the UI may open in your browser (setup help, an email in Gmail). Anything else is refused.
var openableHosts = map[string]bool{
	"myaccount.google.com": true, "support.google.com": true, "mail.google.com": true,
}

// OpenURL opens an https link to an allowed page in your default browser.
func (a *App) OpenURL(link string) error {
	if err := checkOpenable(link); err != nil {
		return err
	}
	runtime.BrowserOpenURL(a.ctx, link)
	return nil
}

func checkOpenable(link string) error {
	u, err := url.Parse(link)
	if err != nil || u.Scheme != "https" || u.User != nil || !openableHosts[u.Hostname()] || u.Port() != "" {
		return errors.New("refusing to open this link")
	}
	return nil
}
