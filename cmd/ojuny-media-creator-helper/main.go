package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"syscall"
)

type request struct {
	Op       string `json:"op"`
	Image    string `json:"image"`
	Device   string `json:"device"`
	Size     string `json:"size"`
	RootSize string `json:"root_size"`
	HomeSize string `json:"home_size"`
	Applet   string `json:"applet"`
	Store    string `json:"store"`
}

type event struct {
	Type string `json:"type"`
	Line string `json:"line,omitempty"`
	Code int    `json:"code,omitempty"`
}

type deviceInfo struct {
	Path      string
	Name      string
	Size      uint64
	ReadOnly  bool
	Removable bool
	USB       bool
	Parent    string
}

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintln(os.Stderr, "usage: ojuny-media-creator-helper <broker|write-iso|write-liveimg>")
		os.Exit(2)
	}
	var err error
	switch os.Args[1] {
	case "broker":
		err = runBroker(os.Args[2:])
	case "write-iso":
		err = runWriteISO(os.Args[2:])
	case "write-liveimg":
		err = runWriteLiveimg(os.Args[2:])
	default:
		err = fmt.Errorf("unknown command: %s", os.Args[1])
	}
	if err != nil {
		fmt.Fprintf(os.Stderr, "ojuny-media-creator-helper: %v\n", err)
		os.Exit(1)
	}
}

func runBroker(args []string) error {
	flags := flag.NewFlagSet("broker", flag.ContinueOnError)
	socketPath := flags.String("socket", "", "Unix socket path")
	helper := flags.String("helper", "", "helper executable")
	bwrap := flags.String("bwrap", "", "bubblewrap executable")
	if err := flags.Parse(args); err != nil {
		return err
	}
	if *socketPath == "" {
		return errors.New("--socket is required")
	}
	if *helper == "" {
		executable, err := os.Executable()
		if err != nil {
			return err
		}
		*helper = executable
	}
	if err := os.MkdirAll(filepath.Dir(*socketPath), 0o700); err != nil {
		return err
	}
	_ = os.Remove(*socketPath)
	listener, err := net.Listen("unix", *socketPath)
	if err != nil {
		return err
	}
	defer listener.Close()
	if err := os.Chmod(*socketPath, 0o600); err != nil {
		return err
	}
	for {
		connection, err := listener.Accept()
		if err != nil {
			return err
		}
		go handleConnection(connection, *helper, *bwrap)
	}
}

func handleConnection(connection net.Conn, helper, bwrap string) {
	defer connection.Close()
	encoder := json.NewEncoder(connection)
	var mutex sync.Mutex
	send := func(value event) {
		mutex.Lock()
		defer mutex.Unlock()
		_ = encoder.Encode(value)
	}
	decoder := json.NewDecoder(connection)
	var req request
	if err := decoder.Decode(&req); err != nil {
		send(event{Type: "log", Line: "invalid write request"})
		send(event{Type: "exit", Code: 2})
		return
	}
	argv, err := helperArgs(req, helper, bwrap)
	if err != nil {
		send(event{Type: "log", Line: err.Error()})
		send(event{Type: "exit", Code: 2})
		return
	}
	pkexec, err := exec.LookPath("pkexec")
	if err != nil {
		send(event{Type: "log", Line: "pkexec is not available"})
		send(event{Type: "exit", Code: 127})
		return
	}
	command := exec.Command(pkexec, argv...)
	stdout, err := command.StdoutPipe()
	if err != nil {
		send(event{Type: "log", Line: err.Error()})
		send(event{Type: "exit", Code: 1})
		return
	}
	stderr, err := command.StderrPipe()
	if err != nil {
		send(event{Type: "log", Line: err.Error()})
		send(event{Type: "exit", Code: 1})
		return
	}
	if err := command.Start(); err != nil {
		send(event{Type: "log", Line: err.Error()})
		send(event{Type: "exit", Code: 1})
		return
	}
	var wait sync.WaitGroup
	stream := func(reader io.Reader) {
		defer wait.Done()
		scanner := bufio.NewScanner(reader)
		scanner.Buffer(make([]byte, 64*1024), 1024*1024)
		for scanner.Scan() {
			send(event{Type: "log", Line: scanner.Text()})
		}
	}
	wait.Add(2)
	go stream(stdout)
	go stream(stderr)
	wait.Wait()
	err = command.Wait()
	code := 0
	if err != nil {
		var exitError *exec.ExitError
		if errors.As(err, &exitError) {
			code = exitError.ExitCode()
		} else {
			code = 1
			send(event{Type: "log", Line: err.Error()})
		}
	}
	send(event{Type: "exit", Code: code})
}

func helperArgs(req request, helper, bwrap string) ([]string, error) {
	if !filepath.IsAbs(req.Image) {
		return nil, errors.New("image path must be absolute")
	}
	if !filepath.IsAbs(req.Device) {
		return nil, errors.New("device path must be absolute")
	}
	switch req.Op {
	case "write-iso":
		return []string{helper, "write-iso", "--image", req.Image, "--device", req.Device}, nil
	case "write-liveimg":
		if req.Size == "" || req.RootSize == "" || req.HomeSize == "" {
			return nil, errors.New("live image sizes are required")
		}
		if !filepath.IsAbs(req.Applet) || !filepath.IsAbs(req.Store) {
			return nil, errors.New("applet and store paths must be absolute")
		}
		argv := []string{
			helper, "write-liveimg",
			"--image", req.Image,
			"--device", req.Device,
			"--size", req.Size,
			"--root-size", req.RootSize,
			"--home-size", req.HomeSize,
			"--applet", req.Applet,
			"--store", req.Store,
		}
		if bwrap != "" {
			argv = append(argv, "--bwrap", bwrap)
		}
		return argv, nil
	default:
		return nil, fmt.Errorf("unsupported write operation: %s", req.Op)
	}
}

func runWriteISO(args []string) error {
	flags := flag.NewFlagSet("write-iso", flag.ContinueOnError)
	image := flags.String("image", "", "ISO image path")
	device := flags.String("device", "", "target device")
	if err := flags.Parse(args); err != nil {
		return err
	}
	if *image == "" || *device == "" {
		return errors.New("--image and --device are required")
	}
	info, err := validateDevice(*device, true)
	if err != nil {
		return err
	}
	imageFile, err := os.Open(*image)
	if err != nil {
		return err
	}
	defer imageFile.Close()
	stat, err := imageFile.Stat()
	if err != nil {
		return err
	}
	if !stat.Mode().IsRegular() {
		return errors.New("image is not a regular file")
	}
	if uint64(stat.Size()) > info.Size {
		return fmt.Errorf("image is larger than %s", info.Path)
	}
	if err := unmountDisk(info); err != nil {
		return err
	}
	target, err := os.OpenFile(info.Path, os.O_WRONLY|os.O_SYNC, 0)
	if err != nil {
		return err
	}
	defer target.Close()
	buffer := make([]byte, 4*1024*1024)
	var written int64
	for {
		count, readErr := imageFile.Read(buffer)
		if count > 0 {
			if _, err := target.Write(buffer[:count]); err != nil {
				return err
			}
			written += int64(count)
			fmt.Printf("PROGRESS %d %d\n", written, stat.Size())
		}
		if readErr == io.EOF {
			break
		}
		if readErr != nil {
			return readErr
		}
	}
	if err := target.Sync(); err != nil {
		return err
	}
	syscall.Sync()
	fmt.Printf("wrote %d bytes to %s\n", written, info.Path)
	return nil
}

func runWriteLiveimg(args []string) error {
	flags := flag.NewFlagSet("write-liveimg", flag.ContinueOnError)
	image := flags.String("image", "", "live image path")
	device := flags.String("device", "", "target device")
	size := flags.String("size", "", "total size")
	rootSize := flags.String("root-size", "", "root size")
	homeSize := flags.String("home-size", "", "home size")
	applet := flags.String("applet", "/nix/store", "ojuny-liveimg executable")
	store := flags.String("store", "/nix/store", "Nix store root")
	bwrap := flags.String("bwrap", "", "bubblewrap executable")
	if err := flags.Parse(args); err != nil {
		return err
	}
	if *image == "" || *device == "" || *size == "" || *rootSize == "" || *homeSize == "" {
		return errors.New("image, device and sizes are required")
	}
	info, err := validateDevice(*device, true)
	if err != nil {
		return err
	}
	if err := unmountDisk(info); err != nil {
		return err
	}
	installArgs := []string{
		*applet, "install",
		"--image", *image,
		"--device", info.Path,
		"--size", *size,
		"--root-size", *rootSize,
		"--home-size", *homeSize,
		"--yes",
	}
	var argv []string
	if filepath.Clean(*store) == "/nix/store" {
		argv = installArgs
	} else {
		if *bwrap == "" {
			return errors.New("bubblewrap is required for a portable Nix store")
		}
		relative := strings.TrimPrefix(*applet, "/nix/store/")
		if relative == *applet {
			return errors.New("applet must live under /nix/store")
		}
		argv = []string{
			*bwrap,
			"--bind", "/", "/",
			"--dev-bind", "/dev", "/dev",
			"--proc", "/proc",
			"--tmpfs", "/nix",
			"--dir", "/nix/store",
			"--bind", *store, "/nix/store",
			"--", "/nix/store/" + relative, "install",
			"--image", *image,
			"--device", info.Path,
			"--size", *size,
			"--root-size", *rootSize,
			"--home-size", *homeSize,
			"--yes",
		}
	}
	command := exec.Command(argv[0], argv[1:]...)
	command.Stdout = os.Stdout
	command.Stderr = os.Stderr
	return command.Run()
}

func validateDevice(path string, allowMounted bool) (deviceInfo, error) {
	absolute, err := filepath.Abs(path)
	if err != nil {
		return deviceInfo{}, err
	}
	resolved, err := filepath.EvalSymlinks(absolute)
	if err != nil {
		return deviceInfo{}, err
	}
	if !strings.HasPrefix(resolved, "/dev/") {
		return deviceInfo{}, errors.New("device must be under /dev")
	}
	stat, err := os.Stat(resolved)
	if err != nil {
		return deviceInfo{}, err
	}
	mode := stat.Mode()
	if mode&os.ModeDevice == 0 || mode&os.ModeCharDevice != 0 {
		return deviceInfo{}, errors.New("target is not a block device")
	}
	name := filepath.Base(resolved)
	sysPath := filepath.Join("/sys/class/block", name)
	if _, err := os.Stat(sysPath); err != nil {
		return deviceInfo{}, errors.New("target is not a whole block disk")
	}
	if _, err := os.Stat(filepath.Join(sysPath, "partition")); err == nil {
		return deviceInfo{}, errors.New("target must be a whole disk, not a partition")
	}
	readOnly, _ := os.ReadFile(filepath.Join(sysPath, "ro"))
	removable, _ := os.ReadFile(filepath.Join(sysPath, "removable"))
	sizeText, err := os.ReadFile(filepath.Join(sysPath, "size"))
	if err != nil {
		return deviceInfo{}, err
	}
	sectors, err := strconv.ParseUint(strings.TrimSpace(string(sizeText)), 10, 64)
	if err != nil {
		return deviceInfo{}, err
	}
	realSys, _ := filepath.EvalSymlinks(sysPath)
	deviceLink, _ := filepath.EvalSymlinks(filepath.Join(sysPath, "device"))
	isUSB := strings.TrimSpace(string(removable)) == "1" ||
		strings.Contains(realSys, "/usb") || strings.Contains(deviceLink, "/usb")
	if !isUSB {
		return deviceInfo{}, errors.New("target is not a USB or removable disk")
	}
	if strings.TrimSpace(string(readOnly)) == "1" {
		return deviceInfo{}, errors.New("target is read-only")
	}
	mounts, err := readMounts()
	if err != nil {
		return deviceInfo{}, err
	}
	system := false
	mounted := false
	for _, mount := range mounts {
		parent := parentDiskForSource(mount.Source)
		if parent == name {
			mounted = true
		}
		if parent == name && (mount.Target == "/" || mount.Target == "/iso" || mount.Target == "/nix/.ro-store") {
			system = true
		}
	}
	if system {
		return deviceInfo{}, errors.New("target backs the running system or live medium")
	}
	if mounted && !allowMounted {
		return deviceInfo{}, errors.New("target or one of its partitions is mounted")
	}
	return deviceInfo{
		Path:      resolved,
		Name:      name,
		Size:      sectors * 512,
		ReadOnly:  strings.TrimSpace(string(readOnly)) == "1",
		Removable: strings.TrimSpace(string(removable)) == "1",
		USB:       isUSB,
		Parent:    name,
	}, nil
}

type mountEntry struct {
	Source string
	Target string
}

func readMounts() ([]mountEntry, error) {
	file, err := os.Open("/proc/mounts")
	if err != nil {
		return nil, err
	}
	defer file.Close()
	var result []mountEntry
	scanner := bufio.NewScanner(file)
	for scanner.Scan() {
		fields := strings.Fields(scanner.Text())
		if len(fields) >= 2 {
			result = append(result, mountEntry{Source: fields[0], Target: fields[1]})
		}
	}
	return result, scanner.Err()
}

func parentDiskForSource(source string) string {
	if !strings.HasPrefix(source, "/dev/") {
		return ""
	}
	resolved, err := filepath.EvalSymlinks(source)
	if err != nil {
		resolved = source
	}
	name := filepath.Base(resolved)
	return parentDisk(name)
}

func parentDisk(name string) string {
	link, err := filepath.EvalSymlinks(filepath.Join("/sys/class/block", name))
	if err != nil {
		return name
	}
	if _, err := os.Stat(filepath.Join(link, "partition")); err == nil {
		return filepath.Base(filepath.Dir(link))
	}
	return filepath.Base(link)
}

func unmountDisk(info deviceInfo) error {
	mounts, err := readMounts()
	if err != nil {
		return err
	}
	for _, mount := range mounts {
		if parentDiskForSource(mount.Source) == info.Name {
			if err := syscall.Unmount(mount.Target, 0); err != nil && err != syscall.EINVAL {
				return fmt.Errorf("could not unmount %s: %w", mount.Target, err)
			}
		}
	}
	syscall.Sync()
	return nil
}
