from django import forms
from .models import *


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


class product_form(forms.ModelForm):
    """
    Form for creating and updating products.
    """

    class Meta:
        model = Product
        fields = [
            "name",
            "description",
            "product_type",
            "manfacturer",
            "model_number",
            "cost_price",
            "selling_price",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "input input-bordered w-full"}),
            "description": forms.Textarea(attrs={"class": "textarea textarea-bordered w-full", "rows": "3"}),
            "product_type": forms.TextInput(attrs={"class": "input input-bordered w-full"}),
            "manfacturer": forms.TextInput(attrs={"class": "input input-bordered w-full"}),
            "model_number": forms.TextInput(attrs={"class": "input input-bordered w-full"}),
            "cost_price": forms.NumberInput(attrs={
                "class": "input input-bordered w-full",
                "step": "0.01",
                "min": "0",
                "placeholder": "Base price without profit"
            }),
            "selling_price": forms.NumberInput(attrs={
                "class": "input input-bordered w-full",
                "step": "0.01",
                "min": "0",
                "placeholder": "Final selling price"
            }),
        }

    def clean(self):
        cleaned_data = super().clean()
        cost_price = cleaned_data.get("cost_price")
        selling_price = cleaned_data.get("selling_price")

        if cost_price and selling_price:
            if selling_price < cost_price:
                raise forms.ValidationError("Selling price cannot be less than cost price.")
        
        return cleaned_data


class quote_form(forms.ModelForm):
    class Meta:
        model = Quote
        fields = ["company_profile", "customer_profile", "tax_profile", "tax_rate"]
        widgets = {
            "company_profile": forms.Select(attrs={"class": "select select-bordered w-full"}),
            "customer_profile": forms.Select(attrs={"class": "select select-bordered w-full"}),
            "tax_profile": forms.Select(attrs={"class": "select select-bordered w-full"}),
            "tax_rate": forms.NumberInput(
                attrs={
                    "class": "input input-bordered w-full",
                    "step": "0.0001",
                    "min": "0",
                    "max": "1",
                    "placeholder": "Manual tax rate (0.0000 to 1.0000)",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only show active tax profiles and companies
        self.fields["tax_profile"].queryset = Tax.objects.filter(is_active=True)
        self.fields["tax_profile"].empty_label = "Select Tax Profile (Optional)"
        self.fields["company_profile"].queryset = Company.objects.filter(is_active=True)
        self.fields["company_profile"].empty_label = "Select Company (Optional)"
        self.fields["company_profile"].required = False  # Make optional during migration
        self.fields["customer_profile"].queryset = Coustomer.objects.all()


class quote_item_form(forms.ModelForm):
    class Meta:
        model = QuoteItem
        fields = ["product", "unit_price", "quantity", "total_price"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.all()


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
