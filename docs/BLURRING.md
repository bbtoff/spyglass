# Blur an export

*[Français](FLOUTAGE.md)* · [Presentation](../README.md)

The editor hides faces, plates or any other area of an export before you share it. Open it from **Exports → an export →
Blur…**. The original is never changed: Spyglass creates a blurred copy, without sound (voices identify people too), found in
**Exports → Blurred versions**.

![Blur editor](en/editor.png)

## In short

1. **Suggest automatically** (optional): areas are suggested, in blue, for heads, faces and plates.
2. **Check**: delete the wrong ones, adjust the others, add what is missing.
3. **Track the area** for things that move.
4. **Create the blurred video**, then watch it before sharing.

The work saves itself: you can close the editor and come back later. Shortcuts: **Space** play / pause · **← →** frame by
frame · **Shift + ← →** one second · **Delete** remove the area · **Esc** cancel or close.

## Areas and key points

- Choose **Rectangle** or **Ellipse** and draw on the video. The area lasts 3 seconds from the moment shown.
- Move forward in the video and drag the area: a **key point** is created, and the area slides in a straight line between
  two points. Add one at each change of direction.
- Pull the ends of its bar in the timeline, or use **Area starts / ends here**, to change how long it lasts.

## Track the area

Tracking follows what is inside the area for up to 10 seconds, with a key point every 0.2 s. Fit the area tightly on the face
or the plate at a moment when it is sharp, then click **Track the area**.

| If tracking stops or drifts | What to do |
|---|---|
| The person turns or gets closer | Put the area back in place at that moment and track again, or enlarge it |
| Something passes in front | Start again after it |
| Fast movement, blur, night | Place key points by hand |
| The area contains mostly background | Tighten it on the face or the plate |

**Always watch the whole video before sharing it.** Detection and tracking can miss something.
