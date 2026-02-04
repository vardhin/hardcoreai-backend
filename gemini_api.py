import os
from typing import Optional, List, Dict, Any
from dotenv import load_dotenv
from google import genai

# Load environment variables
load_dotenv()

class GeminiAPI:
    """
    A comprehensive wrapper for Google's Gemini API.
    Handles authentication, content generation, and error handling.
    """
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize the Gemini API client.
        
        Args:
            api_key: Optional API key. If not provided, will use GEMINI_API_KEY from .env
        """
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY not found. Please set it in .env file or pass it as an argument.")
        
        self.client = genai.Client(api_key=self.api_key)
    
    def generate_content(
        self,
        prompt: str,
        model: str = "gemini-3-flash-preview",
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> str:
        """
        Generate content using Gemini API.
        
        Args:
            prompt: The input prompt/question
            model: The Gemini model to use (default: gemini-3-flash-preview)
            temperature: Controls randomness (0.0 to 1.0)
            max_tokens: Maximum number of tokens to generate
            **kwargs: Additional parameters for the API
        
        Returns:
            Generated text response
        """
        try:
            config = {}
            if temperature is not None:
                config['temperature'] = temperature
            if max_tokens is not None:
                config['max_output_tokens'] = max_tokens
            
            response = self.client.models.generate_content(
                model=model,
                contents=prompt,
                config=config if config else None,
                **kwargs
            )
            
            return response.text
        
        except Exception as e:
            raise Exception(f"Error generating content: {str(e)}")
    
    def generate_content_stream(
        self,
        prompt: str,
        model: str = "gemini-3-flash-preview",
        **kwargs
    ):
        """
        Generate content with streaming response.
        
        Args:
            prompt: The input prompt/question
            model: The Gemini model to use
            **kwargs: Additional parameters for the API
        
        Yields:
            Chunks of generated text
        """
        try:
            response = self.client.models.generate_content_stream(
                model=model,
                contents=prompt,
                **kwargs
            )
            
            for chunk in response:
                yield chunk.text
        
        except Exception as e:
            raise Exception(f"Error in streaming content: {str(e)}")
    
    def chat(
        self,
        messages: List[Dict[str, str]],
        model: str = "gemini-3-flash-preview",
        **kwargs
    ) -> str:
        """
        Have a conversation with the model using chat history.
        
        Args:
            messages: List of message dicts with 'role' and 'content' keys
            model: The Gemini model to use
            **kwargs: Additional parameters for the API
        
        Returns:
            Generated response text
        """
        try:
            # Format messages for Gemini API
            contents = [{"role": msg["role"], "parts": [{"text": msg["content"]}]} 
                       for msg in messages]
            
            response = self.client.models.generate_content(
                model=model,
                contents=contents,
                **kwargs
            )
            
            return response.text
        
        except Exception as e:
            raise Exception(f"Error in chat: {str(e)}")


# Convenience functions
def quick_generate(prompt: str, model: str = "gemini-3-flash-preview") -> str:
    """
    Quick function to generate content without instantiating the class.
    
    Args:
        prompt: The input prompt
        model: The Gemini model to use
    
    Returns:
        Generated text response
    """
    gemini = GeminiAPI()
    return gemini.generate_content(prompt, model)


# Example usage
if __name__ == "__main__":
    # Initialize the API
    gemini = GeminiAPI()
    
    # Simple generation
    response = gemini.generate_content("Explain how AI works in a few words")
    print("Simple Response:", response)
    
    # Generation with parameters
    response = gemini.generate_content(
        prompt="Write a haiku about coding",
        temperature=0.7,
        max_tokens=100
    )
    print("\nHaiku:", response)
    
    # Streaming response
    print("\nStreaming Response:")
    for chunk in gemini.generate_content_stream("Tell me a short story about a robot"):
        print(chunk, end="", flush=True)
    print()
    
    # Chat example
    messages = [
        {"role": "user", "content": "Hello! What's your name?"},
        {"role": "model", "content": "I'm Gemini, an AI assistant."},
        {"role": "user", "content": "Can you help me with Python?"}
    ]
    chat_response = gemini.chat(messages)
    print("\nChat Response:", chat_response)
    
    # Quick generate
    quick_response = quick_generate("What is 2+2?")
    print("\nQuick Response:", quick_response)