from django import forms
from ..models import Coustomer, CustomerAction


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

    def clean_name(self):
        name = self.cleaned_data.get("name")
        if not name or not name.strip():
            raise forms.ValidationError("Customer name is required.")
        return name.strip()


class customer_action_form(forms.ModelForm):
    """
    Form for creating and updating customer follow-up actions.
    """

    class Meta:
        model = CustomerAction
        fields = ["title", "note", "due_date", "done"]

    def clean_title(self):
        title = self.cleaned_data.get("title")
        if not title or not title.strip():
            raise forms.ValidationError("Action title is required.")
        return title.strip()
