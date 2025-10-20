import asyncio
import json
from typing import Optional, Callable
from deepgram import (
    DeepgramClient,
    DeepgramClientOptions,
    LiveTranscriptionEvents,
    LiveOptions,
)
from app.core.logger import get_logger

logger = get_logger(__name__)


class DeepgramService:
    """
    Service class for handling Deepgram real-time audio transcription.
    """

    def __init__(self, api_key: str):
        """
        Initialize Deepgram service with API key.

        Args:
            api_key: Deepgram API key
        """
        self.api_key = api_key
        self.client = None
        self.connection = None
        self.is_connected = False
        self._on_transcript_callback: Optional[Callable] = None
        self._on_utterance_end_callback: Optional[Callable] = None

    async def connect(self):
        """
        Establish connection to Deepgram streaming API.
        """
        try:
            # Create Deepgram client
            config = DeepgramClientOptions(
                options={"keepalive": "true"}
            )
            self.client = DeepgramClient(self.api_key, config)

            # Create websocket connection
            self.connection = self.client.listen.asynclive.v("1")

            # Register event handlers
            self.connection.on(LiveTranscriptionEvents.Open, self._on_open)
            self.connection.on(LiveTranscriptionEvents.Transcript, self._on_message)
            self.connection.on(LiveTranscriptionEvents.UtteranceEnd, self._on_utterance_end)
            self.connection.on(LiveTranscriptionEvents.Error, self._on_error)
            self.connection.on(LiveTranscriptionEvents.Close, self._on_close)

            # Configure live transcription options
            options = LiveOptions(
                model="nova-2",
                language="en-US",
                smart_format=True,
                encoding="linear16",
                sample_rate=16000,
                channels=1,
                interim_results=True,
                utterance_end_ms=1000,
                vad_events=True,
            )

            # Start the connection
            if await self.connection.start(options):
                self.is_connected = True
                logger.info("Deepgram connection established successfully")
                return True
            else:
                logger.error("Failed to start Deepgram connection")
                return False

        except Exception as e:
            logger.error(f"Error connecting to Deepgram: {str(e)}")
            raise

    async def send_audio(self, audio_data: bytes):
        """
        Send audio data to Deepgram for transcription.

        Args:
            audio_data: Raw audio bytes
        """
        if self.connection and self.is_connected:
            try:
                await self.connection.send(audio_data)
            except Exception as e:
                logger.error(f"Error sending audio to Deepgram: {str(e)}")
                raise
        else:
            logger.warning("Deepgram connection not established")

    async def finish(self):
        """
        Signal end of audio stream to Deepgram.
        """
        if self.connection and self.is_connected:
            try:
                await self.connection.finish()
                logger.info("Deepgram stream finished")
            except Exception as e:
                logger.error(f"Error finishing Deepgram stream: {str(e)}")

    async def close(self):
        """
        Close the Deepgram connection.
        """
        if self.connection:
            try:
                await self.connection.finish()
                self.is_connected = False
                logger.info("Deepgram connection closed")
            except Exception as e:
                logger.error(f"Error closing Deepgram connection: {str(e)}")

    def on_transcript(self, callback: Callable):
        """
        Register callback for transcript events.

        Args:
            callback: Async function to call when transcript is received
        """
        self._on_transcript_callback = callback

    def on_utterance_end(self, callback: Callable):
        """
        Register callback for utterance end events.

        Args:
            callback: Async function to call when utterance ends
        """
        self._on_utterance_end_callback = callback

    async def _on_open(self, *args, **kwargs):
        """Handle connection open event."""
        logger.info("Deepgram connection opened")

    async def _on_message(self, *args, **kwargs):
        """Handle incoming transcript messages."""
        try:
            result = kwargs.get("result")
            if result:
                transcript = result.channel.alternatives[0].transcript
                is_final = result.is_final

                if transcript and is_final:
                    logger.info(f"Deepgram transcript (final): {transcript}")
                    if self._on_transcript_callback:
                        await self._on_transcript_callback(transcript, is_final)
                elif transcript:
                    logger.debug(f"Deepgram transcript (interim): {transcript}")
                    if self._on_transcript_callback:
                        await self._on_transcript_callback(transcript, is_final)

        except Exception as e:
            logger.error(f"Error processing Deepgram message: {str(e)}")

    async def _on_utterance_end(self, *args, **kwargs):
        """Handle utterance end event."""
        logger.info("Deepgram detected utterance end")
        if self._on_utterance_end_callback:
            await self._on_utterance_end_callback()

    async def _on_error(self, *args, **kwargs):
        """Handle error events."""
        error = kwargs.get("error")
        logger.error(f"Deepgram error: {error}")

    async def _on_close(self, *args, **kwargs):
        """Handle connection close event."""
        logger.info("Deepgram connection closed")
        self.is_connected = False
