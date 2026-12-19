Images for the main README. They are mockups with demo data, rendered from `src/mock.html`:

    chromium --headless=new --force-device-scale-factor=2 --window-size=1280,800 \
      --screenshot=out.png "file://$PWD/src/mock.html#sidebar"   # views: sidebar, move, drag, dragconfirm, options

`src/mock.html` loads `icon.png` from its own folder: copy `branding/icon-prod/64x64.png` there first.
Replace them with real captures of the app when available.
