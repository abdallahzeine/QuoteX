from django import forms
from ..models import Coustomer


class customer_form(forms.ModelForm):
    """
    Form for creating and updating customers.
    """

    class Meta:
        model = Coustomer
        fields = [
            "name",
            "phone",
        ]
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": "input input-bordered w-full",
                    "placeholder": "Enter customer name",
                    "required": True
                }
            ),
            "phone": forms.TextInput(
                attrs={
                    "class": "input input-bordered w-full",
                    "placeholder": "Enter phone number (optional)"
                }
            ),
        }

    def clean_name(self):
        name = self.cleaned_data.get("name")
        if not name or not name.strip():
            raise forms.ValidationError("Customer name is required.")
        return name.strip()
