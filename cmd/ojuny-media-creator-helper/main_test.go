package main

import "testing"

func TestHelperArgsWriteISO(t *testing.T) {
	argv, err := helperArgs(request{
		Op:     "write-iso",
		Image:  "/tmp/image.iso",
		Device: "/dev/sdz",
	}, "/helper", "")
	if err != nil {
		t.Fatal(err)
	}
	if len(argv) != 6 || argv[0] != "/helper" || argv[1] != "write-iso" {
		t.Fatalf("unexpected argv: %#v", argv)
	}
}

func TestHelperArgsRejectsRelativePaths(t *testing.T) {
	if _, err := helperArgs(request{Op: "write-iso", Image: "image.iso", Device: "/dev/sdz"}, "/helper", ""); err == nil {
		t.Fatal("expected relative image path to fail")
	}
}

func TestHelperArgsLiveImageRequiresSizes(t *testing.T) {
	if _, err := helperArgs(request{
		Op:     "write-liveimg",
		Image:  "/tmp/image.img",
		Device: "/dev/sdz",
		Applet: "/nix/store/x/bin/ojuny-liveimg",
		Store:  "/nix/store",
	}, "/helper", ""); err == nil {
		t.Fatal("expected missing sizes to fail")
	}
}
