from typing import AsyncGenerator
from langchain_openai import ChatOpenAI
from langchain.schema import HumanMessage, SystemMessage
from app.core.logger import get_logger

logger = get_logger(__name__)


class LLMService:
    """
    Service class for handling LLM interactions using LangChain with GPT-3.5.
    """

    def __init__(self, api_key: str, model: str = "gpt-3.5-turbo"):
        """
        Initialize LLM service with OpenAI API key.

        Args:
            api_key: OpenAI API key
            model: Model to use (default: gpt-3.5-turbo)
        """
        self.api_key = api_key
        self.model = model
        self.llm = ChatOpenAI(
            model=model,
            openai_api_key=api_key,
            streaming=True,
            temperature=0.7,
        )
        self.system_prompt = "You are a helpful voice assistant. Provide clear, concise, and natural responses suitable for voice interaction."

    def set_system_prompt(self, prompt: str):
        """
        Set the system prompt for the LLM.

        Args:
            prompt: System prompt to use
        """
        self.system_prompt = prompt
        logger.info(f"System prompt updated")

    async def generate_response(
        self, user_message: str
    ) -> AsyncGenerator[str, None]:
        """
        Generate streaming response from LLM.

        Args:
            user_message: User's message/query

        Yields:
            Text chunks from LLM response
        """
        try:
            logger.info(f"Generating LLM response for: {user_message[:50]}...")

            messages = [
                SystemMessage(content=self.system_prompt),
                HumanMessage(content=user_message),
            ]

            # Stream the response
            async for chunk in self.llm.astream(messages):
                if chunk.content:
                    yield chunk.content

            logger.info("LLM response generation completed")

        except Exception as e:
            logger.error(f"Error generating LLM response: {str(e)}")
            raise

    async def generate_response_with_history(
        self, user_message: str, conversation_history: list
    ) -> AsyncGenerator[str, None]:
        """
        Generate streaming response from LLM with conversation history.

        Args:
            user_message: User's current message
            conversation_history: List of previous messages

        Yields:
            Text chunks from LLM response
        """
        try:
            logger.info(f"Generating LLM response with history for: {user_message[:50]}...")

            messages = [SystemMessage(content=self.system_prompt)]
            messages.extend(conversation_history)
            messages.append(HumanMessage(content=user_message))

            # Stream the response
            async for chunk in self.llm.astream(messages):
                if chunk.content:
                    yield chunk.content

            logger.info("LLM response generation completed")

        except Exception as e:
            logger.error(f"Error generating LLM response: {str(e)}")
            raise
