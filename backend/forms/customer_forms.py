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


class customer_action_form(forms.ModelForm):
    """
    Form for creating and updating customer follow-up actions.
    """

    class Meta:
        model = CustomerAction
        fields = ["title", "note", "due_date", "done"]
        widgets = {
            "title": forms.TextInput(
                attrs={
                    "class": "input input-bordered w-full",
                    "placeholder": "e.g. Send follow-up quote",
                    "required": True,
                }
            ),
            "note": forms.Textarea(
                attrs={
                    "class": "textarea textarea-bordered w-full",
                    "placeholder": "Optional details about this task",
                    "rows": 2,
                }
            ),
            "due_date": forms.DateInput(
                attrs={
                    "class": "input input-bordered w-full",
                    "type": "date",
                }
            ),
        }

    def clean_title(self):
        title = self.cleaned_data.get("title")
        if not title or not title.strip():
            raise forms.ValidationError("Action title is required.")
        return title.strip()
