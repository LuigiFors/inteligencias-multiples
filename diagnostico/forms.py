from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils.html import format_html


class RegisterForm(UserCreationForm):
    first_name = forms.CharField(label="Nombre", max_length=60)
    email = forms.EmailField(label="Correo electrónico")
    accept_privacy = forms.BooleanField(
        label="Acepto el aviso de privacidad",
        error_messages={"required": "Debes aceptar el aviso de privacidad para crear tu cuenta."})
    research_consent = forms.BooleanField(
        required=False,
        label="(Opcional) Acepto que mis respuestas, sin mi nombre ni mi correo, se usen con fines de investigación y mejora del proyecto")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["accept_privacy"].help_text = format_html(
            '<a href="{}" target="_blank" rel="noopener">Leer aviso de privacidad</a>', reverse("diagnostico:privacy"))

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Ya existe una cuenta con ese correo.")
        return email
