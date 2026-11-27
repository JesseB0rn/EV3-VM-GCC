# hwtest: EV3 hardware self-test

Tests a **motor on output port A** (medium or large) and an **EV3 colour
sensor on input port 1**:

1. device detection; type 125 ("connected but not identified") usually means
   a bad cable
2. motor: 1 s forward, 1 s backward and a stepped 360° move, each checked
   against the tacho count
3. sound: a C-major scale
4. LCD: test pattern, then a summary screen (the LED turns green on success
   and red on failure)
5. live view of the reflected light (number, bar graph, min/max); press
   ENTER to quit

The motor starts turning as soon as the program runs.

```sh
make run        # build, download and start (USB; CONN="--bt DEV" / "--wifi")
make debug      # same, with the test results printed in the terminal
```
