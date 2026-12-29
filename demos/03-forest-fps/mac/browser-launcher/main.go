// Forest FPS (Browser).app: hands the web game to the default browser from this computer.
//
// The app that the player starts looks for a running server, starts one if there is none, opens the browser
// and ends at once. It has to end: macOS does not start an app a second time while it runs, it only tries to bring
// it to the front, and there is no window to bring. The server is this same program, started with -serve in a
// session of its own. It listens on 127.0.0.1 only and ends by itself two hours after the last request.
//
// The build script copies the game's finished web build into the folder dist beside this file.
package main

import (
	"bytes"
	"crypto/sha256"
	"embed"
	"flag"
	"fmt"
	"io"
	"io/fs"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path"
	"strconv"
	"strings"
	"sync/atomic"
	"syscall"
	"time"
)

//go:embed all:dist
var files embed.FS

var version = "dev" // set by the build script

// Asked by a second start; the answer names the build, so that a new version does not show an old one's game.
const pingPath = "/.forest-fps-browser"

// The page keeps its settings per address, so the port should stay the same from one start to the next.
const ports = 10

var contentTypes = map[string]string{
	".html": "text/html; charset=utf-8",
	".js":   "text/javascript; charset=utf-8",
	".css":  "text/css; charset=utf-8",
	".json": "application/json; charset=utf-8",
	".md":   "text/plain; charset=utf-8",
	".txt":  "text/plain; charset=utf-8",
	".svg":  "image/svg+xml",
	".png":  "image/png",
	".jpg":  "image/jpeg",
	".webp": "image/webp",
	".glb":  "model/gltf-binary",
	".wasm": "application/wasm",
}

func main() {
	serve := flag.Bool("serve", false, "be the server (used by the program itself)")
	first := flag.Int("port", 8030, "first of the ten ports to try")
	idle := flag.Duration("idle", 2*time.Hour, "the server ends after this time without a request")
	opener := flag.String("open-with", "/usr/bin/open", "program that opens the address")
	flag.Parse()

	var err error
	if *serve {
		err = runServer(*first, *idle)
	} else {
		err = openGame(*first, *idle, *opener)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "Forest FPS:", err)
		if !*serve {
			showError(err)
		}
		os.Exit(1)
	}
}

// openGame shows the game in the browser, from a running server or a new one.
func openGame(first int, idle time.Duration, opener string) error {
	port := findServer(first)
	if port == 0 {
		if err := startServer(first, idle); err != nil {
			return err
		}
		for wait := 0; port == 0 && wait < 100; wait++ {
			time.Sleep(100 * time.Millisecond)
			port = findServer(first)
		}
	}
	if port == 0 {
		return fmt.Errorf("the game's server did not start; ports %d to %d may all be in use", first, first+ports-1)
	}
	address := fmt.Sprintf("http://127.0.0.1:%d/", port)
	fmt.Println(address)
	return exec.Command(opener, address).Run()
}

// startServer starts this program again, detached, so that it goes on when the app has ended.
func startServer(first int, idle time.Duration) error {
	program, err := os.Executable()
	if err != nil {
		return err
	}
	server := exec.Command(program, "-serve", "-port", strconv.Itoa(first), "-idle", idle.String())
	server.SysProcAttr = &syscall.SysProcAttr{Setsid: true}
	return server.Start()
}

// findServer returns the port on which this build of the game is being served, or 0.
func findServer(first int) int {
	client := http.Client{Timeout: 500 * time.Millisecond, Transport: &http.Transport{Proxy: nil}}
	for port := first; port < first+ports; port++ {
		response, err := client.Get(fmt.Sprintf("http://127.0.0.1:%d%s", port, pingPath))
		if err != nil {
			continue
		}
		answer, _ := io.ReadAll(io.LimitReader(response.Body, 200))
		response.Body.Close()
		if string(answer) == buildName() {
			return port
		}
	}
	return 0
}

// buildName differs between builds: index.html names the script by a hash of its content.
func buildName() string {
	page, err := files.ReadFile("dist/index.html")
	if err != nil {
		return "no game inside"
	}
	return fmt.Sprintf("Forest FPS %s %x", version, sha256.Sum256(page))
}

func runServer(first int, idle time.Duration) error {
	if _, err := files.ReadFile("dist/index.html"); err != nil {
		return err
	}
	listener, err := listen(first)
	if err != nil {
		return err
	}
	var last atomic.Int64
	last.Store(time.Now().UnixNano())
	go func() {
		for range time.Tick(min(idle/4, time.Minute)) {
			if time.Since(time.Unix(0, last.Load())) > idle {
				os.Exit(0)
			}
		}
	}()
	return http.Serve(listener, http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		last.Store(time.Now().UnixNano())
		answer(w, r)
	}))
}

func listen(first int) (net.Listener, error) {
	var err error
	for port := first; port < first+ports; port++ {
		var listener net.Listener
		if listener, err = net.Listen("tcp4", fmt.Sprintf("127.0.0.1:%d", port)); err == nil {
			return listener, nil
		}
	}
	return nil, err
}

func answer(w http.ResponseWriter, r *http.Request) {
	header := w.Header()
	header.Set("Cache-Control", "no-store")
	header.Set("X-Content-Type-Options", "nosniff")
	if r.Method != http.MethodGet && r.Method != http.MethodHead {
		http.Error(w, "Not allowed", http.StatusMethodNotAllowed)
		return
	}
	if r.URL.Path == pingPath {
		header.Set("Content-Type", "text/plain; charset=utf-8")
		io.WriteString(w, buildName())
		return
	}
	name := strings.TrimPrefix(r.URL.Path, "/")
	if name == "" {
		name = "index.html"
	}
	// ReadFile refuses folders, and ValidPath refuses "..".
	content, err := files.ReadFile("dist/" + name)
	if err != nil || !fs.ValidPath(name) {
		http.Error(w, "Not found", http.StatusNotFound)
		return
	}
	kind := contentTypes[strings.ToLower(path.Ext(name))]
	if kind == "" {
		kind = "application/octet-stream"
	}
	header.Set("Content-Type", kind)
	http.ServeContent(w, r, "", time.Time{}, bytes.NewReader(content))
}

// showError tells a player who has no terminal. The text is passed as an argument, not as part of the script.
func showError(err error) {
	script := "on run argv\ndisplay alert \"Forest FPS could not start\" message (item 1 of argv)\nend run"
	exec.Command("/usr/bin/osascript", "-e", script, err.Error()).Run()
}
