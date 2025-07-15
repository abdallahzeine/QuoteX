from django import forms
from ..models import Tax


class tax_form(forms.ModelForm):
    """
    Form for creating and updating tax profiles.
    """

    class Meta:
        model = Tax
        fields = ["name", "rate", "description", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "input input-bordered w-full"}),
            "rate": forms.NumberInput(
                attrs={
                    "class": "input input-bordered w-full",
                    "step": "0.0001",
                    "min": "0",
                    "max": "1",
                    "placeholder": "e.g., 0.085 for 8.5%",
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "textarea textarea-bordered w-full",
                    "rows": "3",
                    "placeholder": "Optional description for this tax profile",
                }
            ),
            "is_active": forms.CheckboxInput(attrs={"class": "checkbox checkbox-primary"}),
        }

    def clean_rate(self):
        rate = self.cleaned_data.get("rate")
        if rate < 0:
            raise forms.ValidationError("Tax rate cannot be negative.")
        if rate > 1:
            raise forms.ValidationError("Tax rate cannot exceed 100% (1.0).")
        return rate
