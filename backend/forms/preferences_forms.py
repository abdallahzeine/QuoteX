from django import forms
from ..models import UserPreferences


class UserPreferencesForm(forms.ModelForm):
    class Meta:
        model = UserPreferences
        fields = ['google_api_key']
        widgets = {
            'google_api_key': forms.TextInput(attrs={
                'class': 'input input-bordered w-full',
                'placeholder': 'Enter your Google API Key',
                'type': 'password'
            })
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['google_api_key'].help_text = "Used for OCR text extraction from images"
