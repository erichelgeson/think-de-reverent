nix-shell -p imagemagick --run "magick \
-delay 500 viewer_picts/pict_32256.png \
-delay 15 viewer_picts/pict_32257.png \
-delay 15 viewer_picts/pict_32258.png \
-delay 15 viewer_picts/pict_32259.png \
-delay 15 viewer_picts/pict_32260.png \
-delay 750 viewer_picts/pict_32261.png \
-delay 15 viewer_picts/pict_32260.png \
-delay 15 viewer_picts/pict_32259.png \
-delay 15 viewer_picts/pict_32258.png \
-delay 15 viewer_picts/pict_32257.png \
-loop 0 viewer_picts/think_ref_animated.gif"
cp viewer_picts/think_ref_animated.gif output/
