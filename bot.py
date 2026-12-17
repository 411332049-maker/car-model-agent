"""Discord 進入點：頻道過濾、指令分派、照片排隊。邏輯都在 pipeline.py 等模組裡。

啟動：.venv/Scripts/python bot.py （需先在 .env 設定 DISCORD_TOKEN、CHANNEL_ID）
"""

import asyncio
import logging
import sys

import discord

import recognizer
from config import PROJECT_DIR, ConfigError, load_config
from formatters import format_rate_limited
from pipeline import handle_command, process_photo
from rate_limit import RateLimiter
from storage import Storage
from validate import ValidationError, check_image, precheck_attachment

log = logging.getLogger("carbot")

NO_MENTIONS = discord.AllowedMentions.none()
BAD_FILE_MSG = "📎 只收 jpg / png / webp 格式、8 MB 以內的照片。"


class CarBot(discord.Client):
    def __init__(self, channel_id: int, storage: Storage):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(intents=intents, allowed_mentions=NO_MENTIONS)
        self.channel_id = channel_id
        self.storage = storage
        self.limiter = RateLimiter(limit=3, window=60)
        self.lock = asyncio.Lock()  # 同一時間只跑一個 claude -p，也只有一個 Excel 寫入者

    async def on_ready(self):
        log.info("logged in as %s, watching channel %s", self.user, self.channel_id)

    async def on_message(self, message: discord.Message):
        if message.author.bot or message.channel.id != self.channel_id:
            return
        user_id = str(message.author.id)

        if not message.attachments:
            async with self.lock:
                replies = handle_command(self.storage, user_id, message.content)
            for text in replies or []:
                await message.channel.send(text, allowed_mentions=NO_MENTIONS)
            return

        # 照片附帶的文字一律忽略，不送進 claude -p
        for attachment in message.attachments:
            await self._handle_attachment(message, user_id, attachment)

    async def _reply(self, message: discord.Message, text: str):
        await message.reply(text, mention_author=False, allowed_mentions=NO_MENTIONS)

    async def _handle_attachment(self, message, user_id: str, attachment: discord.Attachment):
        if not precheck_attachment(attachment.filename, attachment.content_type, attachment.size):
            await self._reply(message, BAD_FILE_MSG)
            return
        ok, wait = self.limiter.try_acquire(user_id)
        if not ok:
            await self._reply(message, format_rate_limited(wait))
            return
        try:
            data = await attachment.read()
            ext = check_image(data)
        except ValidationError:
            await self._reply(message, BAD_FILE_MSG)
            return
        except discord.HTTPException:
            log.exception("download failed")
            await self._reply(message, "⚠️ 下載照片失敗，可以再傳一次。")
            return

        try:
            async with message.channel.typing():
                async with self.lock:
                    reply = await process_photo(
                        self.storage, recognizer.recognize, user_id,
                        str(message.channel.id), str(message.id), data, ext,
                    )
        except Exception:
            log.exception("processing failed")
            reply = "⚠️ 這張辨識失敗了，不算進圖鑑，可以再傳一次。"
        await self._reply(message, reply)


def main():
    # Windows 終端機預設 cp950，遇到 emoji 或罕見字會讓 print / 日誌出錯
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(PROJECT_DIR / "bot.log", encoding="utf-8"), logging.StreamHandler()],
    )
    try:
        cfg = load_config()
    except ConfigError as e:
        print(e, file=sys.stderr)
        sys.exit(1)
    bot = CarBot(cfg.channel_id, Storage(cfg.data_dir))
    bot.run(cfg.token, log_handler=None)


if __name__ == "__main__":
    main()
