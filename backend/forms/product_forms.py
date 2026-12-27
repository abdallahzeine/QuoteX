from django import forms
from ..models import Product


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

    def clean(self):
        cleaned_data = super().clean()
        cost_price = cleaned_data.get("cost_price")
        selling_price = cleaned_data.get("selling_price")

        # Check if cost_price is provided and greater than 0
        if not cost_price or cost_price <= 0:
            raise forms.ValidationError("Cost price is required and must be greater than 0.")

        # Check if selling_price is provided and greater than 0
        if not selling_price or selling_price <= 0:
            raise forms.ValidationError("Selling price is required and must be greater than 0.")

        # Check if selling price is not less than cost price
        if selling_price < cost_price:
            raise forms.ValidationError("Selling price cannot be less than cost price.")
        
        return cleaned_data
