from decimal import Decimal

from django import forms

from .models import Entry, Food


class CalculatorForm(forms.Form):
    food = forms.ModelChoiceField(label="Продукт", queryset=Food.objects.none(), empty_label="Выберите продукт")
    grams = forms.DecimalField(label="Вес порции, г", min_value=Decimal("0.01"), max_value=10000,
                               decimal_places=2, initial=100)

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["food"].queryset = Food.available(user)


class PortionForm(CalculatorForm):
    meal = forms.ChoiceField(label="Приём пищи", choices=Entry.Meal)
    request_id = forms.UUIDField(widget=forms.HiddenInput)
    revision = forms.IntegerField(widget=forms.HiddenInput, required=False, min_value=1)


class LabelForm(forms.ModelForm):
    class Meta:
        model = Food
        fields = ["name", "kcal", "protein", "fat", "carbs"]
        labels = {"name": "Название продукта", "kcal": "Энергия, ккал", "protein": "Белки, г",
                  "fat": "Жиры, г", "carbs": "Углеводы, г"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in ("kcal", "protein", "fat", "carbs"):
            ceiling = 1000 if field == "kcal" else 100
            self.fields[field].widget.attrs.update(min=0, max=ceiling)

    def clean(self):
        result = super().clean()
        for field in ("kcal", "protein", "fat", "carbs"):
            value = result.get(field)
            ceiling = 1000 if field == "kcal" else 100
            if value is not None and not 0 <= value <= ceiling:
                self.add_error(field, f"Введите число от 0 до {ceiling}.")
        return result
