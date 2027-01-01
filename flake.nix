{
  description = "Build Ojuny install media and write it to USB devices";

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";

    nom-cache-discovery = {
      url = "github:ojuny-project/nom-cache-discovery";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    ojuny-liveimg = {
      url = "github:ojuny-project/ojuny-liveimg";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    nix-appimage = {
      url = "github:ralismark/nix-appimage/7946addbc0d97e358a6d7aefe5e82310f0fe6b18";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs =
    {
      self,
      nixpkgs,
      flake-utils,
      nom-cache-discovery,
      ojuny-liveimg,
      nix-appimage,
    }:
    flake-utils.lib.eachSystem [ "x86_64-linux" "aarch64-linux" ] (
      system:
      let
        pkgs = import nixpkgs { inherit system; };
        inherit (pkgs) lib;
        pkgsStatic = pkgs.pkgsStatic;

        nom = nom-cache-discovery.packages.${system}.default;
        liveimg = ojuny-liveimg.packages.${system}.liveimg;

        helper = pkgs.buildGoModule {
          pname = "ojuny-media-creator-helper";
          version = "0.1.0";
          src = lib.cleanSource ./.;
          subPackages = [ "cmd/ojuny-media-creator-helper" ];
          vendorHash = null;
          env.CGO_ENABLED = 0;
        };

        runtimeInputs = with pkgs; [
          helper
          nom
          liveimg
          nix
          util-linux
          polkit
          bubblewrap
          proot
          mkpasswd
          coreutils
          shadow
          xdg-utils
        ];

        app = pkgs.python3.pkgs.buildPythonApplication {
          pname = "ojuny-media-creator";
          version = "0.1.0";
          format = "pyproject";
          src = lib.cleanSource ./.;

          nativeBuildInputs = with pkgs; [
            python3.pkgs.setuptools
            wrapGAppsHook4
            makeWrapper
            gobject-introspection
          ];

          buildInputs = with pkgs; [
            gtk4
            libadwaita
            vte-gtk4
            glib
          ];

          propagatedBuildInputs = [ pkgs.python3.pkgs.pygobject3 ];

          nativeCheckInputs = [ pkgs.python3.pkgs.pytestCheckHook ];
          doCheck = true;

          postInstall = ''
            wrapProgram $out/bin/ojuny-media-creator \
              --prefix PATH : ${lib.makeBinPath runtimeInputs}
          '';

          meta = {
            description = "Build Ojuny install media and write it to USB devices";
            license = lib.licenses.gpl3Only;
            mainProgram = "ojuny-media-creator";
            platforms = lib.platforms.linux;
          };
        };

        portableApp = pkgs.writeShellApplication {
          name = "ojuny-media-creator";
          runtimeInputs = with pkgs; [
            app
            helper
            nom
            liveimg
            nix
            gitMinimal
            cacert
            util-linux
            polkit
            coreutils
            mkpasswd
            xdg-utils
          ];
          text = ''
            export SSL_CERT_FILE="${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt"
            exec ${app}/bin/ojuny-media-creator "$@"
          '';
        };

        closureInfo = pkgs.closureInfo { rootPaths = [ portableApp ]; };

        seed = pkgs.runCommand "ojuny-media-creator-seed" {
          nativeBuildInputs = [ pkgs.gnutar pkgs.zstd ];
        } ''
          mkdir -p $out
          cp -r ${closureInfo} $out/closureInfo
          cp ${closureInfo}/registration $out/registration
          (
            cd /
            tar -cf - --mode=u+rw,uga+r --hard-dereference \
              $(sed 's#^/##' ${closureInfo}/store-paths)
          ) | zstd -19 > $out/store.tar.zst
        '';

        staticTools = pkgs.runCommand "ojuny-media-creator-static-tools" { } ''
          mkdir -p $out
          cp ${pkgsStatic.busybox}/bin/busybox $out/busybox
          for tool in \
            sh ash cat chmod cp dirname echo env find grep id kill ln ls mkdir \
            mv printf readlink rm sed sleep sync tar touch true false; do
            ln -s busybox $out/$tool
          done
          cp ${pkgsStatic.bash}/bin/bash $out/bash
          cp ${pkgsStatic.bubblewrap}/bin/bwrap $out/bwrap
          cp ${prootStatic}/bin/proot $out/proot
          cp ${pkgsStatic.zstd}/bin/zstd $out/zstd
        '';

        prootSource = {
          x86_64-linux = {
            url = "https://dl-cdn.alpinelinux.org/alpine/edge/community/x86_64/proot-static-5.4.0-r2.apk";
            hash = "sha256-MLjZZTzN0sc/LiTawPhbfg8HedhRM8s8wQYeVSBl4wo=";
          };
          aarch64-linux = {
            url = "https://dl-cdn.alpinelinux.org/alpine/edge/community/aarch64/proot-static-5.4.0-r2.apk";
            hash = "sha256-aWXALygbTSxG5p8otI65zupEPre8K5ytOvUWOQahhMM=";
          };
        }.${system};

        prootStatic = pkgs.stdenv.mkDerivation {
          pname = "proot-static";
          version = "5.4.0-r2";
          src = pkgs.fetchurl {
            inherit (prootSource) url hash;
          };
          dontConfigure = true;
          dontBuild = true;
          unpackPhase = "tar -xf $src";
          installPhase = ''
            mkdir -p $out/bin
            cp ./usr/bin/proot.static $out/bin/proot
          '';
        };

        portableRun = pkgs.runCommand "ojuny-media-creator-run" { } ''
          cp ${./nix/portable-run.sh} $out
          substituteInPlace $out \
            --replace-fail "@appExe@" "${portableApp}/bin/ojuny-media-creator" \
            --replace-fail "@seedRoot@" "${portableApp}" \
            --replace-fail "@nixStoreBin@" "${pkgs.nix}/bin/nix-store"
          chmod +x $out
        '';

        appdir = pkgs.runCommand "ojuny-media-creator-appdir" { } ''
          mkdir -p \
            $out/usr/bin/tools \
            $out/usr/lib/ojuny-media-creator \
            $out/usr/share/applications \
            $out/usr/share/icons/hicolor/scalable/apps
          cp ${helper}/bin/ojuny-media-creator-helper $out/usr/bin/
          cp -a ${staticTools}/. $out/usr/bin/tools/
          cp ${portableRun} $out/usr/bin/ojuny-media-creator-run
          chmod +x $out/usr/bin/ojuny-media-creator-run $out/usr/bin/ojuny-media-creator-helper
          cp ${seed}/store.tar.zst $out/usr/lib/ojuny-media-creator/store.tar.zst
          cp ${seed}/registration $out/usr/lib/ojuny-media-creator/registration
          cp ${./nix/AppRun} $out/AppRun
          chmod +x $out/AppRun
          cp ${./nix/ojuny-media-creator.desktop} $out/usr/share/applications/ojuny-media-creator.desktop
          cp ${./nix/icon.svg} $out/usr/share/icons/hicolor/scalable/apps/ojuny-media-creator.svg
          ln -s usr/share/applications/ojuny-media-creator.desktop $out/ojuny-media-creator.desktop
          ln -s usr/share/icons/hicolor/scalable/apps/ojuny-media-creator.svg $out/ojuny-media-creator.svg
        '';

        apparch = if system == "x86_64-linux" then "x86_64" else "aarch64";

        appimageRuntime =
          nix-appimage.packages.${system}.appimage-runtimes.appimage-type2-runtime;

        appimage = pkgs.runCommand "ojuny-media-creator-appimage" {
          nativeBuildInputs = [ pkgs.squashfsTools ];
        } ''
          mkdir -p squash-root $out
          cp -a ${appdir}/. squash-root/
          mksquashfs squash-root appimage.squashfs -all-root -noappend
          cat ${appimageRuntime} appimage.squashfs \
            > $out/ojuny-media-creator-0.1.0-${apparch}.AppImage
          chmod +x $out/ojuny-media-creator-0.1.0-${apparch}.AppImage
        '';

        pythonEnv = pkgs.python3.withPackages (ps: [ ps.pytest ps.pygobject3 ]);

        tests = pkgs.runCommand "ojuny-media-creator-tests" {
          nativeBuildInputs = [ pythonEnv ];
        } ''
          cp -r ${lib.cleanSource ./.} source
          cd source
          PYTHONPATH=src pytest -q
          touch $out
        '';
      in
      {
        packages = {
          default = app;
          app = app;
          helper = helper;
          portable = portableApp;
          appimage = appimage;
        };

        apps.default = {
          type = "app";
          program = "${app}/bin/ojuny-media-creator";
        };

        checks = {
          package = app;
          tests = tests;
          default = tests;
        };

        devShells.default = pkgs.mkShell {
          nativeBuildInputs = with pkgs; [
            pythonEnv
            go
            pkg-config
            wrapGAppsHook4
            gobject-introspection
          ];
          buildInputs = with pkgs; [
            gtk4
            libadwaita
            vte-gtk4
            glib
            helper
            nom
            liveimg
            nix
            util-linux
            polkit
            bubblewrap
            proot
            mkpasswd
            coreutils
            xdg-utils
            xvfb-run
            dbus
            gitMinimal
          ];
          shellHook = ''
            export PYTHONPATH="$PWD/src''${PYTHONPATH:+:$PYTHONPATH}"
            export GI_TYPELIB_PATH="${lib.makeSearchPath "lib/girepository-1.0" [
              pkgs.glib
              pkgs.gobject-introspection
              pkgs.gtk4
              pkgs.libadwaita
              pkgs.vte-gtk4
              pkgs.pango
              pkgs.gdk-pixbuf
              pkgs.harfbuzz
            ]}''${GI_TYPELIB_PATH:+:$GI_TYPELIB_PATH}"
          '';
        };

        formatter = pkgs.nixfmt;
      }
    );
}
