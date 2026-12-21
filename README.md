# ShopSight

Try the [one-camera distance test](WALK.md) before deciding where to mount cameras.

For **phone hotspot, Vercel, pairing and startup** follow the [home rehearsal and shift checklist](FIELD.md). The local-only workflow below remains available.

A local stack-light dashboard for five machines and two fixed Wi-Fi cameras. Open it in a phone browser. Each station shows its observed light pattern and an estimated time remaining. A timer reaching zero never marks a job complete.

**Prototype for an approved trial.** Use the machine controls and normal shop procedures for safety, alarms and access. ShopSight cannot tell whether motion has stopped, whether a part is good or whether a door is safe to open.

## Try the demo first

On a Raspberry Pi running Raspberry Pi OS Lite (64-bit) with NetworkManager, install the packages while online. Run as your regular user.

```bash
sudo apt update
sudo apt install -y git python3-numpy python3-pil ffmpeg qrencode dnsmasq-base
git clone https://github.com/ShaunandDavid/ShopSight.git
cd ShopSight
python3 shopsight.py demo
```

Open [localhost:8080](http://127.0.0.1:8080) on the same computer. For a phone on the same trusted network, use the Pi's local IPv4 address in both places. For example, on the optional hotspot below, run `python3 shopsight.py demo --bind 10.42.0.1` and visit [10.42.0.1:8080](http://10.42.0.1:8080). Stop the demo with Ctrl+C.

Demo mode generates two synthetic images in memory and runs the real detector. It uses short example times and permits anyone on that interface to practice calibration. It never opens the live configuration. Changes reset on restart.

## Set up the two cameras

1. Use a dedicated trusted Wi-Fi network. For the Pi hotspot option, see below. Power each camera locally. Point them at the lights only. Avoid people, screens and documents. Get authorization before installing or testing at work.
2. At home, pair each Tapo C110 with the Tapo app on 2.4 GHz Wi-Fi. Plan for internet during initial setup. Create a **local Camera Account** for each in its advanced settings. Use a unique password. Keep audio, recording, cloud storage, automatic tracking and notifications disabled on the cameras. Use color/day mode. Night vision loses the color information.
3. Note each IP address in the camera's device information. Reserve addresses on your router if supported. On the Pi hotspot, check the current address in the app or the DHCP lease file under `/var/lib/NetworkManager/`. If the addresses change, rerun setup and check the mapping.
4. Run the following from the project directory. Use the local camera accounts, never the cloud login. Start with the main stream. Print and scan the admin link privately.

```bash
python3 shopsight.py setup
python3 shopsight.py links --bind 10.42.0.1 --qr admin
python3 shopsight.py run --bind 10.42.0.1
```

Replace 10.42.0.1 with the Pi address if using a different LAN. Open the link on the same network once the server is running. If you scanned early, reload the page. The viewer link is available from a second terminal with `python3 shopsight.py links --bind 10.42.0.1 --qr viewer`. Leave off the QR option to print both URLs. The viewer sees only dashboard data. Admin can fetch stills and edit the mapping. Treat both links as passwords.

[Camera accounts](https://www.tp-link.com/us/support/faq/2790/) · [TP-Link RTSP guide](https://www.tp-link.com/us/support/faq/2680/) · [Tapo offline operation](https://www.tp-link.com/us/support/faq/2742/)

### Optional Pi hotspot

Run `bash hotspot.sh` from the Pi console or over Ethernet SSH **before pairing the cameras**. Set your Wi-Fi country first in `sudo raspi-config`. The script switches wlan0 away from its current network, creates a persistent 2.4 GHz ShopSight hotspot and shows its generated password. It uses 10.42.0.1/24. Avoid using that subnet on another interface. NetworkManager shares any active upstream internet connection. You can use a home Ethernet uplink for pairing, then disconnect it to test offline operation. Keep the Pi isolated from machine networks. No internet or phone hotspot is needed for normal monitoring.

Join ShopSight from the phone and stay connected if Android reports no internet. Keep Chrome in the foreground for chimes. To disable the hotspot and stop automatic reconnection, use the Pi console to run `sudo nmcli connection modify ShopSight connection.autoconnect no` then `sudo nmcli connection down ShopSight`. Reconnect to your normal Wi-Fi as needed.

## Calibrate on the phone

1. Open **Setup** and select one of the five slots and camera A or B. The initial split is three plus two. Match the names to the actual machine numbers.
2. Tap opposite corners of just the translucent light stack on the still. Include all three lenses, including the dark ones. Exclude the stem and nearby reflections. Zoom in and scroll to place the corners. The two lines should separate three equal bands, red at the top, orange in the middle, green at the bottom. The detector assumes upright stacks in this order.
3. Enter typical cycle time in minutes and seconds or leave it blank for elapsed time. Save each station. Recalibration resets that slot's history. Do not map unrelated lights.
4. Compare the dashboard against each actual state during a supervised trial. Test glare and daylight changes. Verify a dropped feed becomes offline. If the camera moves, recheck all its rectangles. Unclear colors, reflections, frozen video or an obstructed lens can yield wrong readings.

| Light | Dashboard behavior |
| --- | --- |
| Green | Running. The estimate begins after a transition from red or orange. |
| Green and red | Running with alarm. The clock continues. |
| Orange | Cycle complete. Shows wait time. Optional foreground chime after an observed run. |
| Red | Door open or alarm. The cause is ambiguous. |
| Dark or conflicting | Light unclear. No completion inferred. |
| Disconnected | Offline. The feed retries automatically. |

The phone highlights estimated time at 30, 20 and 10 seconds. After zero, a positive overtime counter keeps running until the observed lights change. A tool check may extend the cycle. A green feed at startup or after a gap shows **Start unseen**. Timing resumes on the next observed start. After three measured cycles the median of up to 15 recent runs replaces the initial estimate. Timings are per station and reset on process restart. No cycle history is written to disk.

## Operation and troubleshooting

- For automatic startup on the default hotspot, stop the foreground process, then run `bash autostart.sh`. This creates a user service and enables lingering for the current user. Check with `systemctl --user status shopsight`. Stop and disable with `systemctl --user disable --now shopsight`. If you enabled lingering solely for this app, undo it with `sudo loginctl disable-linger "$USER"`.
- Rerunning setup rotates both links and preserves the saved rectangles. Stop the app first and restart it afterward. Credentials live unencrypted in the owner's private `~/.config/shopsight/settings.json` file. Never publish that file. Only use trusted devices on an isolated network. HTTP and RTSP traffic are unencrypted. Never forward these ports or expose the server to the internet.
- FFmpeg requests video over RTSP/TCP, skips audio and samples roughly twice per second into 1536×864 RGB frames. It still decodes incoming video. On a low-memory Pi, check load and latency with both cameras. Use stream2 if necessary and retest the far lamps. Leave enough room for the nearest lamp and keep the farthest lamp clearly separated. Lower resolution can reduce reliability.
- The app holds the latest frames in RAM. It serves single stills on admin request and writes no video or audio. The dashboard polls every half second. State changes need two matching samples. A three-second gap clears live indications. Identical frames from a frozen source can still look current. No latency guarantee.
- If offline, verify IP, local account, RTSP access, color mode and network isolation settings. Camera clients must be reachable by the Pi. Check the app's network settings if the phone switches to mobile data. Do not post camera URLs or images in GitHub issues.

## Verify

Run `python3 -m unittest -v` with Python 3.10+, NumPy, Pillow and FFmpeg 5.1+ with libx264. Tests exercise simulated lamp patterns, timers, access control, configuration and two simultaneous synthetic H.264 RTSP feeds on loopback. Real camera exposure, Wi-Fi range and Pi resource use require on-device checks.
