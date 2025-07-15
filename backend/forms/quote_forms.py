from django import forms
from ..models import Quote, QuoteItem, Tax, Company, Coustomer, Product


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
