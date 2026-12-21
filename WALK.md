# One-camera distance test

Run this on the Pi with **one** powered Tapo camera. The five-machine dashboard, its saved settings and Vercel are independent of this test. No second camera, cloud pairing, account on ShopSight, or new software dependencies are needed. The detector processes the same 1536 × 864 frames at roughly two readings per second, uses the same color thresholds and confirms changes with the same two-reading rule. It tests one light at a time.

## First run at home

1. Connect the Pi, camera, phone and optional laptop to the same trusted home network. Use a normal network where devices can reach each other. Stop a foreground demo with Ctrl+C. If the Pi is hosting its own hotspot, use the Pi desktop Wi-Fi menu to return to your home network first.
2. Use the Tapo app to pair the camera on 2.4 GHz Wi-Fi. Find its IPv4 address under Device Info. Set color/day mode. Under Advanced Settings create a local **Camera Account** for RTSP. The Tapo cloud account is separate. Disable camera recording, audio and cloud features. Use an approved view of the lights only.
3. On the Pi terminal run

```bash
cd ~/ShopSight && git pull --ff-only && python3 walk.py
```

Enter the camera address, local username and password at the prompts. Nothing appears as you type the password. The tool uses the address of the Pi interface that routes to that camera. Scan the **private phone QR** it prints or open the full private link. Anyone with that link on this LAN could see a still or control the test. Keep it out of screenshots. The app uses local HTTP and RTSP. Never forward these ports.

To practice on the Pi with no camera first, run `python3 walk.py --demo` from the updated directory. Change the simulated lamp to practice matching each state. Demo scores cannot measure real distance. Stop with Ctrl+C. After the initial download, `python3 walk.py` works offline on a local network with a configured camera. Use `--bind` with the Pi's local IPv4 address if the printed address is incorrect. The default port is 8090.

## Make a practice tower

Open the printed **laptop test light** URL ending in /target in a laptop browser. This page needs no camera access. Put the display upright, enlarge the browser window, and measure the colored rectangles with a ruler. Adjust width and height to match the diameter and height of the three translucent bands together. Exclude the post and base. If a screen is too small, scale the width, height and test distance by the same factor for an approximate size comparison. A screen has different brightness, reflections and flicker than a real tower.

Choose a steady color, or use Auto cycle to rotate through green, orange, red, green plus red and dark every 40 seconds. Allow time for the light to settle before scoring. A screen cannot validate a working range in the shop.

## Walk back

1. Start at **10 feet** measured from lens to light. Either move the target or move the camera between runs. Stop moving before aiming. Keep the camera upright and the power lead out of the walkway.
2. On the phone tap **Aim at light**. Tap the tower to magnify the still. For tiny targets tap **Zoom closer** and tap the center again. Tap the top left and bottom right corners of all three bands together. Check the horizontal lines. Tap **Use this box**. Zoom affects only your view. The classifier always reads the original detector pixels.
3. Check that the live crop is correct. Enter the distance and choose what you can actually see. Start **Test for 20 seconds**. Keep the lamp unchanged during the test. If it switches, cancel and repeat. A dark test should read Unclear.
4. Change the light and watch the live reading follow it. Test all five patterns without redrawing the box. Check especially for false orange while green or red is on. Move back 5 feet and **Re-aim**. For a promising distance test again near the edge of the frame and with the intended diagonal angle. If only one color was observed, the others remain untested.
5. Tap **Save CSV** before pressing Ctrl+C on the Pi. The last 20 results appear on the page. The coverage line uses the latest result per state at that distance in these rows. Use a new test session when changing the angle or target to keep results distinct. Up to 200 results are held in memory per session. The CSV contains scores and counts only. Send that file for review. The tool keeps no video, photos or credentials on disk.

## How to interpret results

- **Pass** applies to a single steady state at one position. At least 30 readings in 20 seconds, at least 95% raw matches, no wrong confirmed states and no two-second gaps. These are screening thresholds. The percentage is the share of matching frames, not a statistical confidence level.
- **Retest** means a wrong confirmed state or too few raw matches. Recheck box placement, angle, glare and color mode. A box smaller than 3 pixels wide or 9 high is below the detector's hard minimum. Even a larger box can be unreliable.
- **Check feed** or **Interrupted** means check power, Wi-Fi, the camera address, RTSP credentials or Pi load before blaming the lens. The app counts received frames. A camera repeating a frozen picture may still appear steady, so verify real color transitions. If needed compare `python3 walk.py --low` in a separate session.
- Choose a position at least one step closer than the farthest repeatable pass on **all** states, then verify with real lights under actual conditions during an approved trial. Recheck with all cameras running. This test does not establish safe machine access or production readiness.
