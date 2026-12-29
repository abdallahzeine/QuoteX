from django import forms
from ..models import Tax


class tax_form(forms.ModelForm):
    """
    Form for creating and updating tax profiles.

    The rate is typed as a percentage; ``Tax.percentage`` stores it as a
    fraction.
    """

    percentage = forms.DecimalField(
        label="Tax rate (%)",
        min_value=0,
        max_value=100,
        decimal_places=2,
        error_messages={
            "required": "Enter the tax rate, for example 15 for 15%.",
            "min_value": "Tax rate cannot be negative.",
            "max_value": "Tax rate cannot exceed 100%%.",
        },
    )

    class Meta:
        model = Tax
        fields = ["name", "description", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["percentage"] = self.instance.percentage

    def clean(self):
        cleaned_data = super().clean()
        percentage = cleaned_data.get("percentage")
        if percentage is not None:
            self.instance.percentage = percentage
        return cleaned_data
