import os
import re
import base64
from typing import Optional, TYPE_CHECKING
from django.conf import settings

if TYPE_CHECKING:
    from django.contrib.auth.models import User

try:
    from google import genai
    GOOGLE_GENAI_AVAILABLE = True
except ImportError:
    GOOGLE_GENAI_AVAILABLE = False


class OCRProcessor:
    """
    OCR client for extracting structured product data from PDF or image files
    using Google Gemini model.
    """
    
    def __init__(self, api_key: Optional[str] = None, user: Optional["User"] = None):
        """
        Initialize the OCR processor with Google GenAI client.
        
        Args:
            api_key: Google API key. If None, tries to get from user preferences, environment, or Django settings.
            user: Django User instance to get API key from preferences. If None, uses environment/settings.
        """
        if not GOOGLE_GENAI_AVAILABLE:
            raise ImportError("Google GenAI SDK is required. Install with: pip install google-genai")
        
        # Get API key from multiple sources in priority order:
        # 1. Parameter
        # 2. User preferences (database)
        # 3. Environment variable
        # 4. Django settings
        self.api_key = api_key
        
        if not self.api_key and user:
            try:
                # Import here to avoid circular imports
                from backend.models import UserPreferences
                preferences = UserPreferences.get_or_create_for_user(user)
                self.api_key = preferences.google_api_key
            except Exception:
                # Silently continue if database lookup fails
                pass
        
        if not self.api_key:
            self.api_key = (
                os.getenv('GOOGLE_API_KEY') or 
                getattr(settings, 'GOOGLE_API_KEY', None)
            )
        
        # Allow empty API key - raise error only when actually trying to use the service
        if not self.api_key:
            self.client = None
        else:
            # Initialize the client
            try:
                self.client = genai.Client(api_key=self.api_key)
            except Exception as e:
                raise Exception(f"Failed to initialize Google GenAI client: {e}")
    
    def _determine_mime_type(self, file_bytes: bytes) -> str:
        """
        Determine MIME type from file bytes header.
        
        Args:
            file_bytes: The file content as bytes
            
        Returns:
            MIME type string
        """
        # Check PDF signature
        if file_bytes.startswith(b'%PDF'):
            return 'application/pdf'
        
        # Check image signatures
        if file_bytes.startswith(b'\x89PNG'):
            return 'image/png'
        elif file_bytes.startswith(b'\xff\xd8\xff'):
            return 'image/jpeg'
        elif file_bytes.startswith(b'GIF87a') or file_bytes.startswith(b'GIF89a'):
            return 'image/gif'
        elif file_bytes.startswith(b'RIFF') and b'WEBP' in file_bytes[:12]:
            return 'image/webp'
        elif file_bytes.startswith(b'BM'):
            return 'image/bmp'
        
        # Default to PDF if unknown
        return 'application/pdf'
    
    def _clean_markdown_response(self, response_text: str) -> str:
        """
        Remove Markdown formatting from Gemini model response.
        
        Args:
            response_text: Raw response from Gemini model
            
        Returns:
            Cleaned text without Markdown formatting
        """
        if not response_text:
            return ""
        
        # Remove code blocks (triple backticks)
        response_text = re.sub(r'```[a-zA-Z]*\n?', '', response_text)
        response_text = re.sub(r'```', '', response_text)
        
        # Clean up whitespace
        response_text = re.sub(r'\n\s*\n', '\n', response_text)  # Remove extra newlines
        response_text = response_text.strip()
        
        return response_text
    
    def _validate_csv_format(self, csv_text: str) -> bool:
        """
        Validate that the CSV has the expected format and headers.
        
        Args:
            csv_text: CSV content as string
            
        Returns:
            True if valid format, False otherwise
        """
        lines = csv_text.strip().split('\n')
        if not lines:
            return False
        
        # Check header
        header = lines[0].lower()
        required_fields = ['name', 'description', 'selling_price', 'model_number', 'manufacturer']
        
        for field in required_fields:
            if field not in header:
                return False
        
        return True
    
    def extract_text_from_bytes(self, file_bytes: bytes, filename: Optional[str] = None) -> str:
        """
        Extract structured product data from file bytes using Google Gemini.
        
        Args:
            file_bytes: The file content as bytes
            filename: Optional filename for context
            
        Returns:
            CSV string with extracted product data
            
        Raises:
            Exception: If extraction fails or API key is not available
        """
        # Check if API key is available
        if not self.api_key or not self.client:
            raise ValueError(
                "Google API key not available. Please set it in:\n"
                "1. User preferences (database)\n"
                "2. GOOGLE_API_KEY environment variable\n"
                "3. Django settings GOOGLE_API_KEY\n"
                "4. Or pass it as a parameter when creating OCRProcessor"
            )
        
        try:
            # Determine MIME type
            mime_type = self._determine_mime_type(file_bytes)
            
            # Create the prompt for product data extraction
            prompt = """
            Analyze this document and extract information about physical products only. 
            Ignore any services, labor, shipping, or non-physical items.
            
            Extract the following information for each product and format as CSV:
            - name: Product name or title
            - description: Brief product description or specifications
            - selling_price: Price (numbers only, no currency symbols)
            - model_number: Model number, SKU, or item code
            - manufacturer: Brand or manufacturer name
            
            Requirements:
            1. Return ONLY the CSV data with headers: name,description,selling_price,model_number,manufacturer
            2. Include only physical products (exclude services, labor, shipping, taxes)
            3. Use commas as separators and quotes around text fields if they contain commas
            4. If any field is missing, leave it empty but keep the comma
            5. Do not include any explanations or additional text
            6. Price should be numeric only (e.g., 29.99 not $29.99)
            
            CSV format example:
            name,description,selling_price,model_number,manufacturer
            "Widget A","High-quality widget",29.99,WA-001,WidgetCorp
            "Widget B","Premium widget with features",49.99,WB-002,WidgetCorp
            """
            
            # Create content with the image/PDF and prompt
            # Encode file bytes to base64 for the API
            file_data_b64 = base64.b64encode(file_bytes).decode('utf-8')
            
            content_parts = [
                {"text": prompt},
                {"inline_data": {"mime_type": mime_type, "data": file_data_b64}}
            ]
            
            # Generate content using Gemini
            response = self.client.models.generate_content(
                model='gemma-3-27b-it',
                contents=content_parts
            )
            
            if not response.text:
                raise Exception("No response received from Gemini model")
            
            # Clean the response
            cleaned_response = self._clean_markdown_response(response.text)
            
            # Validate CSV format
            if not self._validate_csv_format(cleaned_response):
                # Try to find CSV data in the response
                csv_lines = []
                for line in cleaned_response.split('\n'):
                    if ',' in line and any(field in line.lower() for field in ['name', 'description', 'price']):
                        csv_lines.append(line)
                
                if csv_lines:
                    cleaned_response = '\n'.join(csv_lines)
                else:
                    raise Exception("Could not extract valid CSV data from response")
            
            return cleaned_response
            
        except Exception as e:
            raise Exception(f"Failed to extract product data: {str(e)}")
    
    def process_file_from_bytes(self, file_bytes: bytes, filename: Optional[str] = None) -> str:
        """
        Main entry point for processing file bytes.
        Alias for extract_text_from_bytes for backward compatibility.
        
        Args:
            file_bytes: The file content as bytes
            filename: Optional filename for context
            
        Returns:
            CSV string with extracted product data
        """
        return self.extract_text_from_bytes(file_bytes, filename)


def extract_text_from_bytes(file_bytes: bytes, filename: Optional[str] = None, user: Optional["User"] = None) -> str:
    """
    Convenience function to extract product data from file bytes.
    Creates a new OCRProcessor instance for each call.
    
    Args:
        file_bytes: The file content as bytes
        filename: Optional filename for context
        user: Optional Django User instance to get API key from preferences
        
    Returns:
        CSV string with extracted product data
    """
    processor = OCRProcessor(user=user)
    return processor.extract_text_from_bytes(file_bytes, filename)


# Legacy function name for backward compatibility
def process_file_from_bytes(file_bytes: bytes, filename: Optional[str] = None, user: Optional["User"] = None) -> str:
    """
    Legacy function for backward compatibility.
    """
    return extract_text_from_bytes(file_bytes, filename, user)

