import asyncio
from typing import AsyncGenerator, Optional
from elevenlabs.client import ElevenLabs
from elevenlabs import stream
from app.core.logger import get_logger

logger = get_logger(__name__)


class ElevenLabsService:
    """
    Service class for handling ElevenLabs text-to-speech conversion.
    """

    def __init__(self, api_key: str, voice_id: str = "21m00Tcm4TlvDq8ikWAM"):
        """
        Initialize ElevenLabs service with API key.

        Args:
            api_key: ElevenLabs API key
            voice_id: Voice ID to use for synthesis (default: Rachel)
        """
        self.api_key = api_key
        self.voice_id = voice_id
        self.client = ElevenLabs(api_key=api_key)

    async def text_to_speech_stream(
        self,
        text: str,
        model_id: str = "eleven_turbo_v2",
        voice_settings: Optional[dict] = None,
    ) -> AsyncGenerator[bytes, None]:
        """
        Convert text to speech and stream audio chunks.

        Args:
            text: Text to convert to speech
            model_id: ElevenLabs model ID to use
            voice_settings: Optional voice settings (stability, similarity_boost, etc.)

        Yields:
            Audio chunks as bytes
        """
        try:
            logger.info(f"Converting text to speech: {text[:50]}...")

            # Default voice settings if not provided
            if voice_settings is None:
                voice_settings = {
                    "stability": 0.5,
                    "similarity_boost": 0.75,
                    "style": 0.0,
                    "use_speaker_boost": True,
                }

            # Generate audio stream
            audio_stream = self.client.generate(
                text=text,
                voice=self.voice_id,
                model=model_id,
                stream=True,
                voice_settings=voice_settings,
            )

            # Yield audio chunks
            for chunk in audio_stream:
                if chunk:
                    yield chunk

            logger.info("Text-to-speech conversion completed")

        except Exception as e:
            logger.error(f"Error in text-to-speech conversion: {str(e)}")
            raise

    async def text_to_speech_chunked(
        self,
        text_chunks: AsyncGenerator[str, None],
        model_id: str = "eleven_turbo_v2",
        voice_settings: Optional[dict] = None,
    ) -> AsyncGenerator[bytes, None]:
        """
        Convert streaming text chunks to speech and stream audio.

        Args:
            text_chunks: Async generator yielding text chunks
            model_id: ElevenLabs model ID to use
            voice_settings: Optional voice settings

        Yields:
            Audio chunks as bytes
        """
        try:
            accumulated_text = ""
            sentence_endings = [".", "!", "?", "\n"]

            async for text_chunk in text_chunks:
                accumulated_text += text_chunk

                # Check if we have a complete sentence
                for ending in sentence_endings:
                    if ending in accumulated_text:
                        # Split at the sentence ending
                        sentences = accumulated_text.split(ending)
                        
                        # Process all complete sentences
                        for i in range(len(sentences) - 1):
                            sentence = sentences[i].strip() + ending
                            if sentence.strip():
                                # Convert sentence to speech
                                async for audio_chunk in self.text_to_speech_stream(
                                    sentence, model_id, voice_settings
                                ):
                                    yield audio_chunk

                        # Keep the last incomplete part
                        accumulated_text = sentences[-1]
                        break

            # Process any remaining text
            if accumulated_text.strip():
                async for audio_chunk in self.text_to_speech_stream(
                    accumulated_text, model_id, voice_settings
                ):
                    yield audio_chunk

        except Exception as e:
            logger.error(f"Error in chunked text-to-speech conversion: {str(e)}")
            raise

    def get_available_voices(self):
        """
        Get list of available voices from ElevenLabs.

        Returns:
            List of available voices
        """
        try:
            voices = self.client.voices.get_all()
            return voices
        except Exception as e:
            logger.error(f"Error fetching available voices: {str(e)}")
            raise

    def set_voice(self, voice_id: str):
        """
        Set the voice ID to use for synthesis.

        Args:
            voice_id: Voice ID to use
        """
        self.voice_id = voice_id
        logger.info(f"Voice set to: {voice_id}")
