import sys
import types

class DummyAudioop:
    error = Exception
    def mul(self, cp, size, factor): return b''
    def max(self, cp, size): return 0
    def lin2lin(self, fragment, width, newwidth): return b''
    def ratecv(self, fragment, width, nchannels, inrate, outrate, state): return (b'', None)
    def ulaw2lin(self, fragment, width): return b''
    def lin2ulaw(self, fragment, width): return b''
    def alaw2lin(self, fragment, width): return b''
    def lin2alaw(self, fragment, width): return b''

sys.modules['audioop'] = DummyAudioop()

import asyncio
import json
import os
from flask import Flask
from threading import Thread
import websockets
from werkzeug.serving import make_server

app = Flask('')

@app.route('/')
def home():
    return "AFK System is Live 24/7"

def run_flask():
    port = int(os.getenv("PORT", 8080))
    server = make_server('0.0.0.0', port, app)
    server.serve_forever()

def keep_alive():
    t = Thread(target=run_flask)
    t.daemon = True
    t.start()

RAW_TOKENS = os.getenv("ACCOUNT_TOKEN", "")
TOKENS = [t.strip() for t in RAW_TOKENS.split(",") if t.strip()]

GUILD_ID = os.getenv("GUILD_ID")
CHANNEL_ID = os.getenv("CHANNEL_ID")

class DiscordVoiceAFK:
    def __init__(self, token, guild_id, channel_id, account_index):
        self.token = token
        self.guild_id = guild_id
        self.channel_id = channel_id
        self.account_id = f"Account #{account_index}" 
        self.ws_url = "wss://gateway.discord.gg/?v=9&encoding=json"
        self.sequence = None
        self.user_id = None  

    async def send_heartbeat(self, ws, interval):
        try:
            while True:
                await asyncio.sleep(interval / 1000)
                heartbeat_payload = {"op": 1, "d": self.sequence}
                await ws.send(json.dumps(heartbeat_payload))
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    async def join_voice(self, ws):
        voice_state_payload = {
            "op": 4,
            "d": {
                "guild_id": self.guild_id,
                "channel_id": self.channel_id,
                "self_mute": False,
                "self_deaf": False,
                "self_video": False
            }
        }
        await ws.send(json.dumps(voice_state_payload))

    async def start(self):
        print(f"[*] [{self.account_id}] Starting connection...", flush=True)
        
        while True:
            try:
                async with websockets.connect(self.ws_url, max_size=None, ping_interval=None) as ws:
                    hello_msg = await ws.recv()
                    hello_data = json.loads(hello_msg)
                    
                    heartbeat_task = None
                    if hello_data.get('op') == 10:  
                        interval = hello_data['d']['heartbeat_interval']
                        heartbeat_task = asyncio.create_task(self.send_heartbeat(ws, interval))
                    
                    identify_payload = {
                        "op": 2,
                        "d": {
                            "token": self.token,
                            "capabilities": 8189,
                            "properties": {
                                "os": "Android",
                                "browser": "Discord Android",
                                "device": "phone"
                            },
                            "presence": {
                                "status": "dnd",
                                "since": 0,
                                "activities": [],
                                "afk": False
                            },
                            "compress": False
                        }
                    }
                    await ws.send(json.dumps(identify_payload))

                    async for message in ws:
                        data = json.loads(message)
                        if data.get('s'):
                            self.sequence = data['s']
                            
                        op = data.get('op')
                        t = data.get('t')
                        d = data.get('d', {})

                        if op == 9:
                            print(f"[!] [{self.account_id}] Invalid Session / Rate Limited. Retrying in 10s...", flush=True)
                            await asyncio.sleep(10)
                            break

                        if t == "READY":
                            self.user_id = d.get('user', {}).get('id')
                            print(f"[+] [{self.account_id}] Connected & Ready! Joining Voice Channel...", flush=True)
                            await self.join_voice(ws)

                        elif t == "VOICE_STATE_UPDATE":
                            if self.user_id and d.get('user_id') == self.user_id:
                                current_channel = d.get('channel_id')
                                if current_channel != self.channel_id:
                                    print(f"[!] [{self.account_id}] Rejoining Voice Channel...", flush=True)
                                    await self.join_voice(ws)

                        if op == 7:
                            break

                    if heartbeat_task:
                        heartbeat_task.cancel()

            except websockets.ConnectionClosed as e:
                print(f"[!] [{self.account_id}] Connection dropped ({e.code}). Reconnecting in 7s...", flush=True)
            except Exception as e:
                print(f"[X] [{self.account_id}] Error: {e}", flush=True)

            await asyncio.sleep(7)

async def main():
    tasks = []
    for index, token in enumerate(TOKENS, start=1):
        bot = DiscordVoiceAFK(token, GUILD_ID, CHANNEL_ID, index)
        task = asyncio.create_task(bot.start())
        tasks.append(task)
        
        print(f"[*] Waiting 6 seconds before starting next account...", flush=True)
        await asyncio.sleep(1)
    
    await asyncio.gather(*tasks)

if __name__ == "__main__":
    if not TOKENS or not GUILD_ID or not CHANNEL_ID:
        print("[X] Critical Error: Missing Environment Variables!", flush=True)
        sys.exit(1)
        
    print(f"[*] Total tokens found: {len(TOKENS)}", flush=True)
    keep_alive()
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("[*] Stopped.")
