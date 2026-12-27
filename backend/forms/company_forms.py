from django import forms
from ..models import Company


class company_form(forms.ModelForm):
    """
    Form for creating and updating company profiles.
    """

    class Meta:
        model = Company
        fields = [
            "name",
            "email",
            "phone",
            "tax_code",
            "commercial_registration",
            "terms",
            "street",
            "building",
            "area",
            "post_code",
            "add_no",
            "country",
            "city",
            "short_address",
            "website",
            "logo",
            "is_active",
        ]
        widgets = {"logo": forms.FileInput}

    def clean_email(self):
        email = self.cleaned_data.get("email")
        company_id = self.instance.id if self.instance else None
        if email and Company.objects.filter(email=email).exclude(id=company_id).exists():
            raise forms.ValidationError("A company with this email address already exists.")
        return email
