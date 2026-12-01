
import secrets
import uuid

from django import forms
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordResetForm,
    SetPasswordForm,
    UserCreationForm,
)
from django.contrib.auth.password_validation import (
    MinimumLengthValidator,
    get_default_password_validators,
    password_validators_help_text_html,
    validate_password,
)
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import transaction
from django.db.models import Q

from .models import (
    College,
    ContactMessage,
    Notice,
    StudentBranch,
    StudentSemester,
    StudentProfile,
)


DEFAULT_COLLEGE_NAME = (
    'LKCTC (Lyallpur Khalsa College Technical Campus, Cantt. Road, Jalandhar)'
)


def password_help_text_without_minimum_length():
    validators = [
        validator
        for validator in get_default_password_validators()
        if not isinstance(validator, MinimumLengthValidator)
    ]
    return password_validators_help_text_html(validators)


class AdminLoginForm(forms.Form):
    email = forms.EmailField(
        max_length=254,
        label='Email Address',
        widget=forms.EmailInput(attrs={
            'class': 'form-control form-control-lg',
            'autocomplete': 'email',
            'autofocus': True,
            'placeholder': 'Enter your email address',
        }),
    )

    password = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control form-control-lg',
            'autocomplete': 'current-password',
            'placeholder': 'Enter your password',
        }),
    )

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.request = request
        self.user = None

    def clean(self):
        cleaned_data = super().clean()
        email = cleaned_data.get('email')
        password = cleaned_data.get('password')

        if email and password:
            matching_users = get_user_model()._default_manager.filter(
                email__iexact=email,
            )
            if matching_users.count() != 1:
                raise forms.ValidationError(
                    'The email address or password is incorrect.'
                )

            account = matching_users.first()
            self.user = authenticate(
                self.request,
                username=account.get_username(),
                password=password,
            )

            if self.user is None:
                raise forms.ValidationError(
                    'The email address or password is incorrect.'
                )

            if not self.user.is_staff:
                raise forms.ValidationError(
                    'This account does not have administrator access.'
                )

        return cleaned_data


class AdminRegistrationForm(forms.Form):
    full_name = forms.CharField(
        label='Full Name',
        max_length=120,
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-lg',
            'autocomplete': 'name',
            'placeholder': 'Enter your full name',
        }),
    )

    email = forms.EmailField(
        max_length=254,
        label='Email Address',
        widget=forms.EmailInput(attrs={
            'class': 'form-control form-control-lg',
            'autocomplete': 'email',
            'placeholder': 'Enter your email address',
        }),
    )

    password = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control form-control-lg',
            'autocomplete': 'new-password',
            'placeholder': 'Create a strong password',
        }),
        help_text=password_help_text_without_minimum_length(),
    )

    signup_code = forms.CharField(
        label='Unique Admin Secret Code',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control form-control-lg',
            'autocomplete': 'off',
            'placeholder': 'Enter your admin secret code',
        }),
    )

    def clean_full_name(self):
        return self.cleaned_data['full_name'].strip()

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if get_user_model()._default_manager.filter(
            email__iexact=email,
        ).exists():
            raise forms.ValidationError(
                'This email address is already registered.'
            )
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        if password:
            user_model = get_user_model()
            user = user_model(
                email=cleaned_data.get('email', ''),
                first_name=cleaned_data.get('full_name', ''),
            )
            try:
                validate_password(password, user=user)
            except ValidationError as error:
                self.add_error('password', error)
        return cleaned_data

    def clean_signup_code(self):
        configured_code = settings.ADMIN_SIGNUP_CODE
        if not configured_code:
            raise forms.ValidationError(
                'Admin registration is currently unavailable. '
                'Please contact the site administrator.'
            )
        signup_code = self.cleaned_data['signup_code']
        if not secrets.compare_digest(signup_code, configured_code):
            raise forms.ValidationError('The admin secret code is incorrect.')
        return signup_code

    def save(self):
        if not self.is_valid():
            raise ValueError('Cannot save an invalid admin registration form.')

        user_model = get_user_model()
        email = self.cleaned_data['email']
        with transaction.atomic():
            if user_model._default_manager.filter(
                email__iexact=email,
            ).exists():
                raise forms.ValidationError(
                    'This email address is already registered.'
                )

            username = uuid.uuid4().hex
            while user_model._default_manager.filter(
                username=username,
            ).exists():
                username = uuid.uuid4().hex

            user = user_model(
                username=username,
                email=email,
                first_name=self.cleaned_data['full_name'],
                is_staff=True,
                is_superuser=False,
            )
            user.set_password(self.cleaned_data['password'])
            user.save()
        return user


class StudentRegistrationForm(UserCreationForm):
    username = forms.CharField(
        required=False,
        widget=forms.HiddenInput,
    )

    full_name = forms.CharField(
        label='Full Name',
        max_length=120,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'autocomplete': 'name',
            'placeholder': 'Your full name',
        }),
    )

    college_code = forms.CharField(
        label='College code',
        max_length=32,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'autocomplete': 'off',
            'placeholder': 'Enter your college code',
        }),
    )

    semester = forms.ChoiceField(
        choices=[
            ('', 'Select your semester'),
            *StudentSemester.choices,
        ],
        widget=forms.Select(attrs={
            'class': 'form-select',
        }),
    )

    mobile_number = forms.CharField(
        max_length=24,
        validators=[
            RegexValidator(
                regex=r'^\+?[0-9][0-9\s()\-]{6,22}$',
                message='Enter a valid mobile number.',
            )
        ],
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'type': 'tel',
            'autocomplete': 'tel',
            'placeholder': 'Your mobile number',
        }),
    )

    branch = forms.ChoiceField(
        choices=[
            ('', 'Select your branch'),
            *StudentBranch.choices,
        ],
        widget=forms.Select(attrs={
            'class': 'form-select',
        }),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.college = None
        self.fields['email'].widget.attrs.update({
            'class': 'form-control',
            'autocomplete': 'email',
            'type': 'email',
            'placeholder': 'Your Gmail address',
        })
        self.order_fields([
            'username',
            'full_name',
            'email',
            'college_code',
            'branch',
            'semester',
            'mobile_number',
            'password1',
            'password2',
        ])

        self.fields['password1'].widget.attrs.update({
            'class': 'form-control',
            'autocomplete': 'new-password',
            'placeholder': 'Create a password',
        })
        self.fields['password1'].help_text = (
            password_help_text_without_minimum_length()
        )

        self.fields['password2'].widget.attrs.update({
            'class': 'form-control',
            'autocomplete': 'new-password',
            'placeholder': 'Enter the password again',
        })

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ('username', 'email')

    def clean_username(self):
        username = uuid.uuid4().hex
        while get_user_model().objects.filter(username=username).exists():
            username = uuid.uuid4().hex
        return username

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if not email.endswith('@gmail.com'):
            raise forms.ValidationError('Enter a valid Gmail address.')

        active_student = get_user_model()._default_manager.filter(
            email__iexact=email,
            is_active=True,
            is_staff=False,
            student_profile__isnull=False,
        ).exists()
        if active_student:
            raise forms.ValidationError(
                'This email is already registered. Please login instead.'
            )
        return email

    def clean_college_code(self):
        code = self.cleaned_data['college_code'].strip()
        self.college = College.objects.filter(code__iexact=code).first()
        if self.college is None:
            raise forms.ValidationError(
                'Enter a valid college code provided by your college.'
            )
        return code

    def clean(self):
        return super().clean()

    @transaction.atomic
    def save(self, commit=True):
        email = self.cleaned_data['email']
        existing_active_student = get_user_model()._default_manager.select_for_update().filter(
            email__iexact=email,
            is_active=True,
            is_staff=False,
            student_profile__isnull=False,
        ).exists()
        if existing_active_student:
            raise forms.ValidationError(
                'This email is already registered. Please login instead.'
            )

        user = super().save(commit=False)
        user.first_name = self.cleaned_data['full_name']

        if commit:
            user.save()
            StudentProfile.objects.create(
                user=user,
                full_name=self.cleaned_data['full_name'],
                college_name=self.college.name,
                college=self.college,
                mobile_number=self.cleaned_data['mobile_number'],
                branch=self.cleaned_data['branch'],
                semester=self.cleaned_data['semester'],
            )

        return user


class StudentSetPasswordForm(SetPasswordForm):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['new_password1'].help_text = (
            password_help_text_without_minimum_length()
        )


class StudentLoginForm(AuthenticationForm):

    college_code = forms.CharField(
        label='College Code',
        max_length=32,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'autocomplete': 'organization',
            'placeholder': 'Enter your college code',
        }),
    )

    remember_me = forms.BooleanField(required=False)

    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': (
            'The college code, Gmail address, or password is incorrect.'
        ),
    }

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(request, *args, **kwargs)

        self.college = None

        self.order_fields([
            'college_code',
            'username',
            'password',
            'remember_me',
        ])

        self.fields['username'].label = 'Gmail address'

        self.fields['username'].widget.attrs.update({
            'class': 'form-control form-control-lg',
            'autocomplete': 'email',
            'type': 'email',
            'placeholder': 'Enter your Gmail address',
        })

        self.fields['password'].widget.attrs.update({
            'class': 'form-control',
            'autocomplete': 'current-password',
            'placeholder': 'Enter your password',
        })

        self.fields['remember_me'].widget.attrs.update({
            'class': 'form-check-input',
        })

    def clean(self):
        cleaned_data = self.cleaned_data
        code = cleaned_data.get('college_code', '').strip()
        email = cleaned_data.get('username', '').strip()
        password = cleaned_data.get('password')
        self.college = (
            College.objects.filter(code__iexact=code).first()
            if code else None
        )

        if email and password and self.college:
            candidates = get_user_model().objects.filter(
                Q(email__iexact=email) | Q(username__iexact=email),
                is_active=True,
                is_staff=False,
                student_profile__college=self.college,
            ).distinct()
            self.user_cache = next(
                (
                    candidate
                    for candidate in candidates
                    if candidate.check_password(password)
                ),
                None,
            )

        if self.user_cache is None:
            raise forms.ValidationError(
                self.error_messages['invalid_login'],
                code='invalid_login',
            )

        self.user = self.user_cache
        self.confirm_login_allowed(self.user_cache)
        return cleaned_data

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)

        if user.is_staff:
            raise forms.ValidationError(
                self.error_messages['invalid_login'],
                code='invalid_login',
            )

        if not hasattr(user, 'student_profile'):
            raise forms.ValidationError(
                self.error_messages['invalid_login'],
                code='invalid_login',
            )

        if (
            self.college is None
            or user.student_profile.college_id != self.college.pk
        ):
            raise forms.ValidationError(
                self.error_messages['invalid_login'],
                code='invalid_login',
            )


class StudentPasswordResetForm(PasswordResetForm):
    email = forms.EmailField(
        label='Registered Gmail address',
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'autocomplete': 'email',
            'placeholder': 'Enter your registered Gmail address',
        }),
    )

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if not email.endswith('@gmail.com'):
            raise forms.ValidationError('Enter a valid Gmail address.')
        return email

    def get_users(self, email):
        active_students = get_user_model()._default_manager.filter(
            email__iexact=email,
            is_active=True,
            is_staff=False,
            student_profile__isnull=False,
        )
        return (
            user for user in active_students
            if user.has_usable_password()
        )


class NoticeForm(forms.ModelForm):

    class Meta:
        model = Notice

        fields = [
            'title',
            'description',
            'category',
            'college',
            'target_branch',
            'pdf_file',
            'expiry_date',
            'is_important',
            'is_published',
        ]

        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter notice title',
            }),

            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Enter notice details',
                'rows': 5,
            }),

            'category': forms.Select(attrs={
                'class': 'form-select',
            }),

            'college': forms.Select(attrs={
                'class': 'form-select',
            }),

            'target_branch': forms.Select(attrs={
                'class': 'form-select',
            }),

            'expiry_date': forms.DateInput(attrs={
                'type': 'date',
                'class': 'form-control',
            }),

            'pdf_file': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'accept': '.pdf,application/pdf',
            }),

            'is_important': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
            }),

            'is_published': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
            }),
        }


class ContactForm(forms.ModelForm):

    class Meta:
        model = ContactMessage

        fields = [
            'name',
            'email',
            'subject',
            'message',
        ]

        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'autocomplete': 'name',
                'placeholder': 'Your name',
            }),

            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'autocomplete': 'email',
                'placeholder': 'you@example.com',
            }),

            'subject': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'How can we help?',
            }),

            'message': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 5,
                'placeholder': 'Write your message',
            }),
        }
