# Zigbee, Wi-Fi and BLE in smart homes

Sources: general, well-established facts about these wireless technologies (e.g. Connectivity Standards Alliance Zigbee FAQ, csa-iot.org), plus AirQube brochure facts where marked.

## Zigbee
- Zigbee is a low-power wireless standard for smart home and building devices, based on the IEEE 802.15.4 radio standard and operating mainly in the 2.4 GHz band.
- Topology: mesh. Mains-powered Zigbee devices (such as smart panels and switches) can pass messages along to other devices, so the network can extend further through the home.
- Self-healing: if one route or device fails, messages can be re-routed through other devices, which adds reliability.
- Range: typically about 10 to 100 metres between devices depending on power and surroundings (walls reduce range); the mesh extends coverage beyond a single hop.
- Power use: low. Many battery-powered Zigbee devices such as sensors, remotes and buttons can run for a long time on batteries.
- Bandwidth: low (about 250 kbps at 2.4 GHz), which is plenty for control messages like on/off, dimming and sensor reports, but not for video or large data.
- Internet dependence: Zigbee device-to-device communication is local and does not need the internet. Internet is only needed for remote access from outside the home, cloud features or voice assistants.
- Ecosystem: Zigbee is an open, global standard with a large ecosystem of certified products from many brands, used by major smart home platforms.
- Security: Zigbee is secure by design, using AES-128 encryption.
- Typical uses: smart switches and panels, lights and dimmers, sensors, remotes, smart locks, curtain motors and other control devices.

## Wi-Fi
- Wi-Fi is the common home wireless network used by phones, laptops and many smart devices.
- Topology: star. Each device connects directly to the Wi-Fi router, so range and reliability depend on the router's coverage.
- Power use: higher than Zigbee or BLE, so battery-powered Wi-Fi sensors and remotes drain batteries faster; Wi-Fi suits mains-powered devices.
- Bandwidth: high, suitable for video, cameras and streaming.
- Many Wi-Fi smart devices rely on cloud services, so remote and sometimes local app control can depend on internet or cloud availability.
- Typical uses: phones, computers, cameras, smart TVs, speakers, and connecting gateways or hubs to the home network and cloud.

## BLE (Bluetooth Low Energy)
- BLE is a low-power version of Bluetooth, used for short-range communication.
- Topology: usually a direct (point-to-point) connection between a phone and a device, though Bluetooth Mesh also exists.
- Range: short, typically within a room or nearby area.
- Power use: very low, good for battery devices.
- Internet dependence: none for the local Bluetooth link; control is usually from a phone nearby.
- Typical uses: initial device setup and pairing, nearby control from a phone, wearables and some sensors.

## Comparison
| | Zigbee | Wi-Fi | BLE |
|---|---|---|---|
| Topology | Mesh (self-healing) | Star (via router) | Mostly direct phone-to-device |
| Power use | Low | Higher | Very low |
| Range | Medium, extended by mesh | Medium, depends on router | Short |
| Bandwidth | Low (control messages) | High (video, data) | Low |
| Best for | Many small smart home devices | High-data devices, internet link | Setup, nearby control |

## Why AirQube uses Zigbee
- AirQube uses Zigbee for its smart devices: the AirQube Brochure 2026 lists the AirGateway as a "Zigbee Smart Gateway" with "Reliable Mesh Connectivity", and the AirRemote with "Zigbee 3.0 Connectivity".
- Zigbee's low power, self-healing mesh and local control suit a home with many switches, panels, sensors, remotes and locks.
- The gateway or hub connects the Zigbee devices to the home network and the app/cloud: G1 connects over Wi-Fi (2.4 GHz and 5 GHz), and G1 Pro connects over Wi-Fi and Ethernet (LAN). The Z08 and Z10 control panels also have built-in Zigbee and BLE gateways.
- The AirHome Pro app controls AirQube devices remotely with the required internet connectivity; local physical panel controls work without Wi-Fi or internet.
- Device capacity stated in the brochures: G1 supports up to 128 Zigbee and 4 BLE devices; G1 Pro supports up to 200 Zigbee and 16 BLE devices; Z08 and Z10 support up to 128 Zigbee and 6 BLE sub-devices.
