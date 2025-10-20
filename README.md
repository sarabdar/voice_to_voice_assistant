# Voice-to-Voice Agent API

This document describes the WebSocket-based voice-to-voice agent endpoint that enables real-time voice conversations with AI.

## Overview

The voice agent provides a complete pipeline for voice-to-voice interaction:

1. **Audio Input** → Client sends audio packets via WebSocket
2. **Transcription** → Deepgram transcribes audio in real-time
3. **LLM Processing** → GPT-3.5 (via LangChain) generates intelligent responses
4. **Speech Synthesis** → ElevenLabs converts text response to natural speech
5. **Audio Output** → Synthesized audio is streamed back to client

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure API Keys

Add the following to your `.env` file:

```env
DEEPGRAM_API_KEY="your_deepgram_api_key"
OPENAI_API_KEY="your_openai_api_key"
ELEVENLABS_API_KEY="your_elevenlabs_api_key"
ELEVENLABS_VOICE_ID="21m00Tcm4TlvDq8ikWAM"  # Optional: Default is Rachel voice
```

### 3. Get API Keys

- **Deepgram**: https://console.deepgram.com/
- **OpenAI**: https://platform.openai.com/api-keys
- **ElevenLabs**: https://elevenlabs.io/app/settings/api-keys

## API Endpoints

### WebSocket Endpoint

**URL**: `ws://localhost:8000/api/v1/voice/voice-stream`

### Health Check

**URL**: `GET http://localhost:8000/api/v1/voice/health`

Returns the status of all configured services.

## WebSocket Protocol

### Client → Server Messages

#### 1. Audio Data (Binary)
Send raw audio bytes directly as binary WebSocket messages.

**Audio Format Requirements**:
- Encoding: Linear16 (PCM)
- Sample Rate: 16000 Hz
- Channels: 1 (Mono)

#### 2. Control Messages (JSON)

**End Audio Stream**:
```json
{
  "type": "audio_end"
}
```

**Update Configuration**:
```json
{
  "type": "config",
  "voice_id": "21m00Tcm4TlvDq8ikWAM",
  "system_prompt": "You are a helpful assistant..."
}
```

### Server → Client Messages

All server messages are JSON formatted.

#### 1. Ready
```json
{
  "type": "ready",
  "message": "Voice agent ready"
}
```

#### 2. Transcript
```json
{
  "type": "transcript",
  "text": "Hello, how can I help you?"
}
```

#### 3. LLM Start
```json
{
  "type": "llm_start",
  "message": "Generating response..."
}
```

#### 4. Audio Start
```json
{
  "type": "audio_start",
  "message": "Streaming audio response..."
}
```

#### 5. Audio Chunk
```json
{
  "type": "audio",
  "data": "base64_encoded_audio_data"
}
```

#### 6. Response Complete
```json
{
  "type": "response_complete",
  "text": "Full LLM response text"
}
```

#### 7. Configuration Updated
```json
{
  "type": "config_updated",
  "message": "Voice updated to 21m00Tcm4TlvDq8ikWAM"
}
```

#### 8. Error
```json
{
  "type": "error",
  "message": "Error description"
}
```

## Example Client Implementation (JavaScript)

```javascript
// Connect to WebSocket
const ws = new WebSocket('ws://localhost:8000/api/v1/voice/voice-stream');

ws.onopen = () => {
  console.log('Connected to voice agent');
};

ws.onmessage = async (event) => {
  const data = JSON.parse(event.data);
  
  switch(data.type) {
    case 'ready':
      console.log('Agent ready, start sending audio');
      startAudioCapture();
      break;
      
    case 'transcript':
      console.log('User said:', data.text);
      break;
      
    case 'audio':
      // Decode base64 audio and play
      const audioData = atob(data.data);
      playAudio(audioData);
      break;
      
    case 'response_complete':
      console.log('AI response:', data.text);
      break;
      
    case 'error':
      console.error('Error:', data.message);
      break;
  }
};

// Send audio data
function sendAudio(audioBuffer) {
  ws.send(audioBuffer);
}

// Update configuration
function updateVoice(voiceId) {
  ws.send(JSON.stringify({
    type: 'config',
    voice_id: voiceId
  }));
}
```

## Example Client Implementation (Python)

```python
import asyncio
import websockets
import json
import base64

async def voice_agent_client():
    uri = "ws://localhost:8000/api/v1/voice/voice-stream"
    
    async with websockets.connect(uri) as websocket:
        # Wait for ready message
        message = await websocket.recv()
        data = json.loads(message)
        print(f"Server: {data}")
        
        # Send audio data (example with file)
        with open("audio.raw", "rb") as f:
            audio_data = f.read()
            await websocket.send(audio_data)
        
        # Signal end of audio
        await websocket.send(json.dumps({"type": "audio_end"}))
        
        # Receive responses
        while True:
            message = await websocket.recv()
            data = json.loads(message)
            
            if data["type"] == "audio":
                # Decode and save audio
                audio_bytes = base64.b64decode(data["data"])
                # Play or save audio_bytes
                
            elif data["type"] == "response_complete":
                print(f"AI: {data['text']}")
                break

asyncio.run(voice_agent_client())
```

## Architecture

### Service Classes

#### DeepgramService (`app/services/deepgram_service.py`)
- Manages WebSocket connection to Deepgram
- Streams audio for real-time transcription
- Detects utterance boundaries
- Provides callbacks for transcripts and utterance end events

#### LLMService (`app/services/llm_service.py`)
- Integrates with OpenAI GPT-3.5 via LangChain
- Supports streaming responses
- Configurable system prompts
- Conversation history support

#### ElevenLabsService (`app/services/elevenlabs_service.py`)
- Converts text to natural speech
- Supports streaming text-to-speech
- Sentence-based chunking for faster response
- Configurable voice selection

### Flow Diagram

```
Client Audio → WebSocket → Deepgram → Transcript
                                ↓
                            LLM (GPT-3.5)
                                ↓
                          Text Chunks
                                ↓
                          ElevenLabs
                                ↓
                          Audio Chunks → WebSocket → Client
```

## Configuration Options

### Deepgram Settings
- Model: `nova-2`
- Language: `en-US`
- Sample Rate: `16000 Hz`
- Utterance End: `1000ms`

### LLM Settings
- Model: `gpt-3.5-turbo`
- Temperature: `0.7`
- Streaming: Enabled

### ElevenLabs Settings
- Model: `eleven_turbo_v2`
- Voice: Configurable (default: Rachel)
- Stability: `0.5`
- Similarity Boost: `0.75`

## Error Handling

The system includes comprehensive error handling:
- API key validation on connection
- Service connection failures
- Audio processing errors
- Graceful WebSocket disconnection
- Automatic cleanup of resources

## Performance Considerations

- **Latency**: End-to-end latency typically 2-4 seconds
- **Streaming**: All services use streaming to minimize delay
- **Chunking**: LLM responses are chunked by sentence for faster TTS
- **Concurrent Processing**: Async/await pattern for optimal performance

## Troubleshooting

### Connection Issues
- Verify all API keys are set in `.env`
- Check the health endpoint: `GET /api/v1/voice/health`
- Review logs for specific error messages

### Audio Quality Issues
- Ensure audio format matches requirements (16kHz, mono, linear16)
- Check network bandwidth for streaming
- Adjust Deepgram utterance_end_ms if needed

### Response Delays
- Check API rate limits
- Monitor network latency
- Consider using faster ElevenLabs models

## Running the Server

```bash
python main.py
```

Or with uvicorn directly:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

## Testing

Access the API documentation at:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## License

See main project LICENSE file.
