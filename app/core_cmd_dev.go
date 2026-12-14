//go:build dev

package main

import (
	"os"
	"os/exec"
	"path/filepath"
)

// `wails dev` builds with the dev tag: run the core from the repo with uv.
func coreCommand() (*exec.Cmd, error) {
	wd, err := os.Getwd() // wails dev runs in app/
	if err != nil {
		return nil, err
	}
	cmd := exec.Command("uv", "run", "--quiet", "python", "-m", "offerseer_core")
	cmd.Dir = filepath.Join(wd, "..", "core")
	cmd.Stderr = os.Stderr
	return cmd, nil
}
