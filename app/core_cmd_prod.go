//go:build !dev

package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
)

// Release builds: the packaged core lives in core/ next to the OfferSeer executable.
func coreCommand() (*exec.Cmd, error) {
	exe, err := os.Executable()
	if err != nil {
		return nil, err
	}
	name := "offerseer-core"
	if runtime.GOOS == "windows" {
		name += ".exe"
	}
	path := filepath.Join(filepath.Dir(exe), "core", name)
	if _, err := os.Stat(path); err != nil {
		return nil, fmt.Errorf("OfferSeer core not found at %s", path)
	}
	cmd := exec.Command(path)
	cmd.Stderr = os.Stderr
	return cmd, nil
}
