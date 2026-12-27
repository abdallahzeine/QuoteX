from django import forms
from ..models import Tax


class tax_form(forms.ModelForm):
    """
    Form for creating and updating tax profiles.
    """

    class Meta:
        model = Tax
        fields = ["name", "rate", "description", "is_active"]

    def clean_rate(self):
        rate = self.cleaned_data.get("rate")
        if rate < 0:
            raise forms.ValidationError("Tax rate cannot be negative.")
        if rate > 1:
            raise forms.ValidationError("Tax rate cannot exceed 100% (1.0).")
        return rate
