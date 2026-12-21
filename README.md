# ChirpNote

**Send text between nearby devices using only a speaker and a microphone.** Type a message on one device, play it as a short burst of tones and watch the other device reconstruct the text. Once the HTML file is open on both devices, messages travel through the air without Wi-Fi, Bluetooth or a shared server.

[Try it on one device](#try-it-on-one-device) · [Send a real message](#send-a-real-message) · [How the receiver works](#how-the-receiver-works) · [Web gateway](#browse-a-page-by-sound) · [Tests](#source-and-tests)

![Measured frequencies in the sample WAV. A rising synchronization chirp precedes seven header intervals and thirteen intervals of message data and error checks. Each interval has six simultaneous tones.](docs/hello-tones.png)

*The tones in [hello.wav](hello.wav) spell “Hello from ChirpNote!” Each column after the chirp shows the six frequencies detected during one 80 millisecond interval.*

## What you can do

- **Send and receive messages** in the same browser window, including Hindi, English and emoji. A transmission can carry up to 570 UTF-8 bytes.
- **Recover a partial transfer** by replaying the missing packet on the sender. ChirpNote also corrects small errors automatically.
- **Save and decode WAV files** to experiment with the modem without a second device.
- **Request a web page excerpt** through a nearby online device. Its operator reviews the address, fetches the page and chooses what text to send back.

The standalone app uses JavaScript and the Web Audio API. The optional local server uses the Python standard library. This is an experimental project. Real-world reliability depends on the devices, the room and microphone processing.

## Get the project

For the standalone messenger, open [ChirpNote.html](ChirpNote.html) on GitHub, choose **Download raw file** and open the saved file in a desktop browser. The same file runs on both devices.

For the sample WAV, optional gateway and tests, choose **Code → Download ZIP** on GitHub and extract the archive. You can also clone the repository with Git.

```sh
git clone https://github.com/jaymin66oi-design/ChirpNote.git
cd ChirpNote
```

## Try it on one device

1. Open the downloaded **ChirpNote.html** in Chrome or Edge. Use a full browser tab with JavaScript enabled.
2. Select **Run self-test**. This runs the modem with simulated noise and echo. It uses neither the microphone nor the speaker.
3. Choose **Decode WAV** and select **hello.wav**. The received text should be **Hello from ChirpNote!**
4. Type your own message, click **Save WAV**, then decode that file. Decoding uses the first audio channel.

The HTML file contains the complete messenger, modem, styles and audio code. It works offline. No build, external libraries, accounts or API keys are needed.

## Send a real message

1. Open **ChirpNote.html** on both devices. Keep them about 30–60 cm apart in a quiet room. Use the built-in speakers. Start at low volume and increase gradually if needed.
2. On the receiving device, click **Start listening**. Grant microphone access and wait for **Listening**.
3. On the sending device, leave the default **Hello!** in the box and click **Send by sound**. The sound lasts about 1.7 seconds.
4. Check the receiving screen for the exact text. The sender only knows when playback has finished. If a packet was missed, choose that packet on the sender and click **Replay**. The receiver keeps partial messages for up to five minutes of inactivity.
5. To reply, start listening on the first sender, then send from the other device. Wait for each playback to finish. The sender pauses its own receiver through playback and for a short guard interval after it.

Keep both windows in the foreground with the screen awake. For an offline demonstration, you can turn off Wi-Fi, mobile data and Bluetooth after opening the app. Nearby people may hear, record, replay or send messages. Avoid private data, access tokens and personal links. The checksums detect accidental errors. They do not establish who sent a message.

## If the browser blocks microphone access

Use the included local launcher on the affected device. It requires Python 3.10 or newer with its standard library. In a terminal inside the extracted folder containing **start.py**, run one of the following commands.

**Windows**

```powershell
py start.py
```

**macOS or Linux**

```sh
python3 start.py
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/) on that same device. Leave the terminal open. Press Ctrl+C to stop. If the port is busy, add `--port 8766` and open the address printed by the launcher. The launcher binds only to the local device, so each device needs its own copy.

## Browse a page by sound

The offline device sends the address through sound. An online helper device retrieves the page through its internet connection. Its operator checks and sends a plain-text reply through sound.

1. On the **online device**, start the helper in the extracted folder with `python3 start.py --gateway` or `py start.py --gateway` on Windows. Open the printed address on that device. The header should say **Web gateway**.
2. On the **offline device**, open **ChirpNote.html** or use the local launcher without the gateway option.
3. Select **Start listening** on both devices. Wait for both microphones to start.
4. On the offline device, select **Web request** and send the default `https://example.com/` address.
5. On the gateway, review the received address. Choose **Fetch preview** only for an address you trust. Read or edit the result and select **Send excerpt by sound**. Wait for the text to arrive on the offline device.

The web helper accepts public HTTPS domain names on port 443 with IPv4 connectivity. It checks DNS answers and uses the selected IP address with the original hostname for TLS. It rejects private destinations, redirects and unsupported content. It uses no browser cookies. It reads up to 256 KiB of uncompressed HTML or plain text, skips scripts and returns up to 570 UTF-8 bytes. Enter the final URL if you encounter a redirect. Login pages, JavaScript applications, images, video and complex sites are outside the scope of this text reader. Review every URL before requesting it. The site can see the gateway's IP address.

### Optional Android gateway

A computer is the simplest first test. To try an Android phone as the gateway, keep the browser open on the phone and run the helper locally with [Termux](https://termux.dev/en/). Install Python and Git, then clone the project in your Termux home directory.

```sh
pkg install python git
git clone https://github.com/jaymin66oi-design/ChirpNote.git
cd ChirpNote
python start.py --gateway
```

Open the printed address in the phone's browser. Allow microphone permission for that browser. Android can suspend background apps. Keep the Termux session running. This mobile setup has not been verified on physical devices. There is no native iOS or Android package.

## Troubleshooting

| Symptom | What to try |
| --- | --- |
| No microphone prompt | Open the page in a full browser window. Try the localhost launcher. Check the browser's site permission and the operating system's microphone permission. |
| No received text | Listen first, then transmit. Check the speaker output and microphone selection. Keep other audio apps quiet. Change distance or volume slightly. |
| Some packets are missing | Wait until the entire send ends. Select the missing packet on the sender and replay it. Keep the receiving page open. |
| Frequent errors | Move away from reflective walls, turn off voice isolation or noise suppression if possible, and avoid Bluetooth headsets or a loudspeaker that distorts. |
| No response from the web helper | Check that the gateway started with `--gateway`. Use the exact printed address and keep the gateway online. The operator must fetch and send the reply manually. |
| WAV works but the microphone does not | The codec is running. Check microphone permissions, audio processing and whether the device passes tones up to 5,550 Hz. |

## How the receiver works

1. **Listen.** Select **Start listening** to request microphone access. ChirpNote converts the incoming audio to 16,000 mono samples per second. The receiver pauses during its own transmissions.
2. **Find the start.** A short rising tone lets `syncScore()` locate a packet even if the microphone was started well before playback.
3. **Read six frequencies.** `hearSlot()` checks the energy at 96 frequencies with the Goertzel algorithm and picks one from each group of 16. Each choice represents four bits. Six choices carry 24 coded bits.
4. **Check for errors.** `readBytes()` reverses the frequency mapping. `repair()` corrects small errors. The receiver checks the header and payload checksums before accepting the packet.
5. **Show the message.** `Inbox.accept()` assembles the packets in order and decodes the complete byte sequence as UTF-8. The result appears under **Received**.

### Signal format and limits

- **Message framing.** UTF-8 bytes are split into at most six packets of 95 bytes each. The header includes a version, type, random 16-bit transfer ID, index, count, length and CRC-16. A CRC-32 covers the metadata and body. The receiver collects valid packets out of order and suppresses duplicates in memory.
- **Modulation.** Each 80 ms interval carries six simultaneous tones. Each tone chooses one of 16 possible frequencies, which carries four bits. The six groups together use 96 frequencies from 800 to 5,550 Hz in 50 Hz steps. This gives 24 coded bits per interval or 300 raw bits per second. The effective text rate is lower due to synchronization, error correction and packet metadata.
- **Reliability.** A 60 ms swept tone marks each packet. The receiver correlates against it, measures the 96 frequencies using Goertzel filters, reverses the lane and tone rotations, and checks the packet. A shortened Reed–Solomon code over GF(16) corrects up to two wrong tone choices per lane in a protected block. More severe interference can require replay.
- **Audio.** Signal processing uses mono 16 kHz samples. Web Audio plays the generated signal. A microphone worklet or legacy callback supplies PCM samples to a streaming resampler and decoder. Audio is processed locally. The app has no automatic network fallback for message delivery.
- **Limitations.** The channel is half-duplex. There is no automatic acknowledgement, pairing, encryption or sender authentication. The message limit is 570 UTF-8 bytes. A full 570-byte send takes about 27 seconds. The receiver's partial-message cache is temporary. Refreshing clears it.

## Source and tests

| File | Purpose |
| --- | --- |
| [ChirpNote.html](ChirpNote.html) | Standalone interface, inline modem script and browser audio script |
| [start.py](start.py) | Local server and optional HTML-to-text helper |
| [hello.wav](hello.wav) | A sample ChirpNote transmission |
| [tests/modem.cjs](tests/modem.cjs) | Packet sizes, noise, echo, clock error, error correction, replay and WAV tests |
| [tests/flow.cjs](tests/flow.cjs) | Two app instances with simulated browser controls, audio devices and web preview |
| [tests/test_gateway.py](tests/test_gateway.py) | Local HTTP requests, address validation, HTML parsing and mocked HTTPS responses |

To modify the app, edit the readable HTML directly. The script with ID **modem** contains the encoder, streaming receiver and packet assembly. The script with ID **app** handles the interface, playback, capture and optional previews. The test scripts use those exact embedded scripts. No separate bundling step is required.

For developer tests use Node.js 18+ and Python 3.10+ from the project folder. On Windows, replace `python3` with `py`.

```sh
node tests/modem.cjs
node tests/flow.cjs
python3 tests/test_gateway.py -v
```

The supplied tests simulate sound and use a mock for the external website. They do not verify a particular browser, a physical microphone or a live public web response. Use the two-device procedure above for a hardware check.

## Inspiration

[Normie’s SoundFi demonstration](https://www.youtube.com/watch?v=9LRYMIxyc5o) inspired this project. ChirpNote implements its own packet format. Use ChirpNote at both ends of the link.

## Further reading

- [Microphone permissions and browser contexts](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia)
- [Web Audio worklets](https://developer.mozilla.org/en-US/docs/Web/API/AudioWorkletNode)
- [Python TLS client contexts](https://docs.python.org/3/library/ssl.html)

