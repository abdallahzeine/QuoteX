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
        widgets = {
            "name": forms.TextInput(attrs={"class": "input input-bordered w-full"}),
            "email": forms.EmailInput(attrs={"class": "input input-bordered w-full"}),
            "phone": forms.TextInput(attrs={"class": "input input-bordered w-full"}),
            "tax_code": forms.TextInput(attrs={"class": "input input-bordered w-full"}),
            "commercial_registration": forms.TextInput(
                attrs={"class": "input input-bordered w-full"}
            ),
            "terms": forms.Textarea(
                attrs={
                    "class": "textarea textarea-bordered w-full",
                    "rows": 4,
                    "placeholder": "Enter terms and conditions for this company..."
                }
            ),
            "street": forms.TextInput(attrs={"class": "input input-bordered w-full"}),
            "building": forms.TextInput(attrs={"class": "input input-bordered w-full"}),
            "area": forms.TextInput(attrs={"class": "input input-bordered w-full"}),
            "post_code": forms.TextInput(
                attrs={"class": "input input-bordered w-full"}
            ),
            "add_no": forms.TextInput(attrs={"class": "input input-bordered w-full"}),
            "country": forms.TextInput(attrs={"class": "input input-bordered w-full"}),
            "city": forms.TextInput(attrs={"class": "input input-bordered w-full"}),
            "short_address": forms.TextInput(
                attrs={"class": "input input-bordered w-full"}
            ),
            "website": forms.URLInput(attrs={"class": "input input-bordered w-full"}),
            "logo": forms.FileInput(attrs={"class": "file-input file-input-bordered w-full"}),
            "is_active": forms.CheckboxInput(attrs={"class": "checkbox checkbox-primary"}),
        }

    def clean_email(self):
        email = self.cleaned_data.get("email")
        company_id = self.instance.id if self.instance else None
        if email and Company.objects.filter(email=email).exclude(id=company_id).exists():
            raise forms.ValidationError("A company with this email address already exists.")
        return email
