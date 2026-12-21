# ShopSight · home rehearsal and shift checklist

This version supports a phone hotspot as the only network. Both cameras and the Pi must stay within its range. Leaving with your phone disconnects the cameras, even if someone else still has the cloud page open. At work, arrange permission for the cameras, personal hotspot and offsite machine telemetry before a trial. Use the existing simulation for a presentation if approval is pending.

## 1. Get the update at home

Use the keyboard and screen attached to the Pi. Stop the demo with Ctrl+C. If still on the Pi access point, switch to the saved home profile via the desktop Wi-Fi menu. The SSH session over that access point will disconnect. Open Terminal and run

```bash
cd ~/ShopSight && git pull --ff-only && python3 pair.py
```

The 64-character line is a **public pairing ID**. It is safe to submit for enrolment. The file ~/.config/shopsight/device.key stays private. Repeating the command reuses the same ID. Do not publish credentials, dashboard links, Wi-Fi codes or camera snapshots.

For deployment owners, put the public ID in SHOPSIGHT_PAIR on the production Vercel project and redeploy. A missing ID disables the API. Replacing the ID after generating a new device key revokes both old credentials on the new deployment. Remove access to old deployments when rotating. Verify that the deployment URL matches HOST in remote.py before using the publisher. This repository's example host is for its owner only. Forks must deploy their own project and set their own hostname.

## 2. Test before touching any cameras

```bash
cd ~/ShopSight && python3 launch.py
```

- Choose **2** for cloud demo. Scan the private viewer QR with your phone and open the link. The cloud screen must say **Demo · simulated**. A working local page alone does not prove that the remote dashboard is getting data.
- Turn phone Wi-Fi off and check that the remote counters still move over cellular. Stop the demo with Ctrl+C. The remote page should clear within about 20 seconds of the last update. A network or cache failure can clear it earlier. Never run demo and live publishing at the same time.
- Run the same launcher again for other choices. A QR link grants viewer access to anyone with a copy. It disappears from the address bar when opened. Use option **6** to see it again. Keep the local admin QR separate.

## 3. Switch to your phone hotspot at home

Set a distinct name, new strong password and 2.4 GHz on your phone hotspot. Disable automatic hotspot shutdown for the test. Charge your phone. Check your tethering allowance. Do not reuse a photographed password. From the Pi keyboard in ~/ShopSight run

```bash
bash phone.sh
```

This switches wlan0 onto your phone, disables automatic startup of the Pi hotspot and preserves its profile. It prints the Pi's address. The old 10.42.0.1 address applies only to the Pi-hosted network. If the helper fails, use the Pi's desktop Wi-Fi selector. To switch back, run `bash phone.sh restore` at the Pi. Rotating an exposed hotspot password is important before using it again. Switching networks can require changing camera Wi-Fi settings and repeating setup.

## 4. Connect the two cameras

- Use Tapo cameras with local RTSP support. Use a **second** phone or tablet with the Tapo app on the Samsung hotspot for onboarding if the phone hosting the hotspot can't join the camera's temporary network. Keep the hotspot running throughout. Use the camera power supplies.
- Follow [TP-Link setup](https://www.tp-link.com/us/support/faq/2742/). Create a separate [Camera Account](https://www.tp-link.com/us/support/faq/2680/) on each under Advanced Settings. Use color mode, disable audio, recording and cloud services. Check camera privacy settings independently. A phone hotspot gives cameras internet access too.
- Record the two camera IPv4 addresses from device information. From ~/ShopSight run `python3 launch.py`, option **3**. Enter camera A and B addresses and local credentials. Try the main stream first. Confirm the trusted network. Choose y for cloud only if approved. The service starts now and at boot with these settings. Option **4** checks both RTSP ports, the local feed status and cloud read access. Port access alone does not verify login, video or correct lamp readings.
- If the phone blocks clients from reaching each other, both devices may show connected while the feeds stay offline. Use the private Pi network with a separate internet uplink or another approved LAN. Changes in camera IP require option **3** again. It preserves rectangles and rotates local links.
- Open the admin QR from option **5** on a device on the same trusted network. The Pi desktop browser also works using the printed link. Set each slot to its actual machine number. The cloud only displays Machine 1–5 in slot order. Check camera A/B and every rectangle against the live still. Use only the three light bands. Save each separately. Set each estimate for its operation. Use the machine controls to verify status.
- With both live feeds running, test red, green, orange and red plus green at home with colored targets. Check actual RGB exposure in the approved trial. Unplug a camera to confirm offline behavior. Reboot the Pi with hotspot active and check both feeds after boot. Bring the Pi, two cameras and all three power supplies. Bring the keyboard and screen as a fallback during commissioning.

## 5. At the start of a shift

Turn on the same hotspot first, power the cameras and Pi, then check the viewer page. Look for **Remote monitor**, two active feeds and the last update time. Recheck mapping if cameras moved. Compare against the real lights through a complete cycle. Orange alone confirms completion in this application. Never use the dashboard to authorize entry or decide whether motion has stopped.

To change to an approved Wi-Fi network, move the cameras and Pi to it. Run option **3** for new camera addresses or **7** if only the Pi profile changed. To turn off remote updates, use option **7** and answer n for cloud. To stop automatic startup, run `systemctl --user disable --now shopsight`.

## Cloud behavior and costs

The Pi sends an HTTPS update on state changes and roughly every eight seconds otherwise. The browser checks every four seconds and estimates time between checks. A cloud chime can lag or miss brief changes. Keep the page in the foreground. The server accepts distinct publisher and viewer credentials. It holds only the latest numbered snapshot in a regional Vercel Runtime Cache for up to 25 seconds and rejects snapshots at 20 seconds. A cache miss shows offline. This is not production history or an audit log. Camera links, images, names and credentials are excluded from the status payload. The provider may log connection metadata. Vercel requests and cache operations count toward plan usage. Close unused viewers.

To deploy changes, build from the repo root with the Vercel Other preset. Only the generated public folder and api/status.js with its dependency are needed. Keep preview deployments protected and credentials out of Git. Test with `node --test test-cloud.mjs` and `python3 -m unittest -v`.
