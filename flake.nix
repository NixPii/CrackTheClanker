{
  description = "Crack a whip at your terminal";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      inherit (nixpkgs) lib;
      forAll = f: lib.genAttrs [ "x86_64-linux" "aarch64-linux" ]
        (system: f nixpkgs.legacyPackages.${system});
      # qt adds the front end for X11 and GNOME, at the cost of a much bigger closure.
      build = pkgs: qt: pkgs.python3Packages.buildPythonApplication {
        pname = "cracktheclanker";
        version = "0.7.0";
        pyproject = true;
        src = self;
        build-system = [ pkgs.python3Packages.setuptools ];
        dependencies = with pkgs.python3Packages;
          [ pygobject3 pycairo ] ++ lib.optional qt pyqt6;
        nativeBuildInputs = [ pkgs.wrapGAppsHook4 pkgs.gobject-introspection ]
          ++ lib.optional qt pkgs.qt6.wrapQtAppsHook;
        buildInputs = [ pkgs.gtk4 pkgs.gtk4-layer-shell ] ++ lib.optional qt pkgs.qt6.qtbase;
        nativeCheckInputs = [ pkgs.python3Packages.unittestCheckHook ];
        dontWrapGApps = true;
        dontWrapQtApps = true;
        preFixup = ''
          makeWrapperArgs+=(
            "''${gappsWrapperArgs[@]}"
            ${lib.optionalString qt ''"''${qtWrapperArgs[@]}"''}
            ${lib.optionalString qt "--set WHIP_LIBX11 ${pkgs.xorg.libX11}/lib/libX11.so.6"}
            --set WHIP_LAYER_SHELL ${pkgs.gtk4-layer-shell}/lib/libgtk4-layer-shell.so.0
            --prefix PATH : ${lib.makeBinPath
              ([ pkgs.pipewire ] ++ lib.optional qt pkgs.xdotool)}
          )
        '';
        meta = { mainProgram = "whip"; license = lib.licenses.mit; };
      };
    in {
      packages = forAll (pkgs: {
        default = build pkgs false;
        x11 = build pkgs true;
      });
    };
}
