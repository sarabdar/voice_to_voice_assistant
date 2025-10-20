import asyncio
import json
import base64
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from fastapi.responses import JSONResponse
from pydantic_settings import BaseSettings
from app.core.logger import get_logger
from app.services.deepgram_service import DeepgramService
from app.services.llm_service import LLMService
from app.services.elevenlabs_service import ElevenLabsService
import os

logger = get_logger(__name__)

router = APIRouter()


class VoiceAgentConfig(BaseSettings):
    """Configuration for Voice Agent services."""
    DEEPGRAM_API_KEY: str = os.getenv("DEEPGRAM_API_KEY", "")
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    ELEVENLABS_API_KEY: str = os.getenv("ELEVENLABS_API_KEY", "")
    ELEVENLABS_VOICE_ID: str = os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")


@router.websocket("/voice-stream")
async def voice_stream_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time voice-to-voice conversation.
    
    Flow:
    1. Client sends audio packets via WebSocket
    2. Audio is streamed to Deepgram for transcription
    3. When Deepgram detects utterance end, transcript is sent to LLM (GPT-3.5)
    4. LLM response is chunked and sent to ElevenLabs for TTS
    5. Audio response is streamed back to client
    """
    await websocket.accept()
    logger.info("WebSocket connection established")
    
    # Load configuration
    config = VoiceAgentConfig()
    
    # Validate API keys
    if not config.DEEPGRAM_API_KEY:
        await websocket.send_json({"error": "Deepgram API key not configured"})
        await websocket.close()
        return
    
    if not config.OPENAI_API_KEY:
        await websocket.send_json({"error": "OpenAI API key not configured"})
        await websocket.close()
        return
    
    if not config.ELEVENLABS_API_KEY:
        await websocket.send_json({"error": "ElevenLabs API key not configured"})
        await websocket.close()
        return
    
    # Initialize services
    deepgram_service = DeepgramService(config.DEEPGRAM_API_KEY)
    llm_service = LLMService(config.OPENAI_API_KEY)
    elevenlabs_service = ElevenLabsService(
        config.ELEVENLABS_API_KEY,
        config.ELEVENLABS_VOICE_ID
    )
    
    # State management
    current_transcript = ""
    is_processing = False
    
    async def handle_transcript(transcript: str, is_final: bool):
        """Handle transcribed text from Deepgram."""
        nonlocal current_transcript
        
        if is_final:
            current_transcript = transcript
            logger.info(f"Final transcript received: {transcript}")
    
    async def handle_utterance_end():
        """Handle utterance end event from Deepgram."""
        nonlocal current_transcript, is_processing
        
        if current_transcript and not is_processing:
            is_processing = True
            logger.info(f"Processing utterance: {current_transcript}")
            
            try:
                # Send transcript to client
                await websocket.send_json({
                    "type": "transcript",
                    "text": current_transcript
                })
                
                # Generate LLM response and convert to speech
                await process_and_respond(current_transcript)
                
                # Clear transcript
                current_transcript = ""
                
            except Exception as e:
                logger.error(f"Error processing utterance: {str(e)}")
                await websocket.send_json({
                    "type": "error",
                    "message": str(e)
                })
            finally:
                is_processing = False
    
    async def process_and_respond(user_text: str):
        """Process user text through LLM and convert response to speech."""
        try:
            # Notify client that LLM is processing
            await websocket.send_json({
                "type": "llm_start",
                "message": "Generating response..."
            })
            
            # Get LLM response chunks
            llm_response_full = ""
            
            async def text_chunk_generator():
                """Generator to yield LLM chunks."""
                nonlocal llm_response_full
                async for chunk in llm_service.generate_response(user_text):
                    llm_response_full += chunk
                    yield chunk
            
            # Send LLM chunks to ElevenLabs and stream audio back
            await websocket.send_json({
                "type": "audio_start",
                "message": "Streaming audio response..."
            })
            
            async for audio_chunk in elevenlabs_service.text_to_speech_chunked(
                text_chunk_generator()
            ):
                # Encode audio as base64 for WebSocket transmission
                audio_base64 = base64.b64encode(audio_chunk).decode('utf-8')
                await websocket.send_json({
                    "type": "audio",
                    "data": audio_base64
                })
            
            # Send completion message with full LLM response
            await websocket.send_json({
                "type": "response_complete",
                "text": llm_response_full
            })
            
            logger.info("Response processing completed")
            
        except Exception as e:
            logger.error(f"Error in process_and_respond: {str(e)}")
            raise
    
    try:
        # Connect to Deepgram
        await deepgram_service.connect()
        
        # Register callbacks
        deepgram_service.on_transcript(handle_transcript)
        deepgram_service.on_utterance_end(handle_utterance_end)
        
        # Send ready message to client
        await websocket.send_json({
            "type": "ready",
            "message": "Voice agent ready"
        })
        
        # Main loop: receive audio from client and send to Deepgram
        while True:
            try:
                # Receive message from client
                message = await websocket.receive()
                
                if "bytes" in message:
                    # Audio data received
                    audio_data = message["bytes"]
                    await deepgram_service.send_audio(audio_data)
                    
                elif "text" in message:
                    # JSON message received
                    data = json.loads(message["text"])
                    
                    if data.get("type") == "audio_end":
                        # Client signals end of audio
                        await deepgram_service.finish()
                        logger.info("Audio stream ended by client")
                        
                    elif data.get("type") == "config":
                        # Client sends configuration updates
                        if "voice_id" in data:
                            elevenlabs_service.set_voice(data["voice_id"])
                            await websocket.send_json({
                                "type": "config_updated",
                                "message": f"Voice updated to {data['voice_id']}"
                            })
                        
                        if "system_prompt" in data:
                            llm_service.set_system_prompt(data["system_prompt"])
                            await websocket.send_json({
                                "type": "config_updated",
                                "message": "System prompt updated"
                            })
                    
            except WebSocketDisconnect:
                logger.info("WebSocket disconnected by client")
                break
            except Exception as e:
                logger.error(f"Error in main loop: {str(e)}")
                await websocket.send_json({
                    "type": "error",
                    "message": str(e)
                })
    
    except Exception as e:
        logger.error(f"Error in voice stream endpoint: {str(e)}")
        await websocket.send_json({
            "type": "error",
            "message": str(e)
        })
    
    finally:
        # Cleanup
        await deepgram_service.close()
        logger.info("WebSocket connection closed, services cleaned up")


@router.get("/health")
async def health_check():
    """Health check endpoint for voice agent service."""
    config = VoiceAgentConfig()
    
    return JSONResponse({
        "status": "healthy",
        "services": {
            "deepgram": bool(config.DEEPGRAM_API_KEY),
            "openai": bool(config.OPENAI_API_KEY),
            "elevenlabs": bool(config.ELEVENLABS_API_KEY),
        }
    })
