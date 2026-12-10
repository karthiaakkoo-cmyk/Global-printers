"""Create User / Edit User."""
import re

from django import forms
from django.contrib.auth.models import User
from django.db import models
from django.contrib.auth.password_validation import validate_password

from ..models import Department, UserProfile


# --------------------------------------------------------------------------
# Users (Create User / Edit User)
# --------------------------------------------------------------------------
class UserForm(forms.Form):
    """One form for a login (Django User) + its ERP profile (UserProfile)."""
    full_name = forms.CharField(label='Full Name', max_length=150,
                                widget=forms.TextInput(attrs={'placeholder': 'Enter Full Name'}))
    emp_no = forms.CharField(label='Emp NO', max_length=30, required=False,
                             widget=forms.TextInput(attrs={'placeholder': 'Employee No'}))
    email = forms.EmailField(label='Email Address', widget=forms.EmailInput(attrs={'placeholder': 'Enter Email Address'}))
    mobile = forms.CharField(label='Mobile Number', max_length=20,
                             widget=forms.TextInput(attrs={'placeholder': 'Enter Mobile Number', 'inputmode': 'tel'}))
    department = forms.ModelChoiceField(queryset=Department.objects.none(), required=False,
                                        empty_label='Select Department')
    section = forms.CharField(max_length=80, required=False)
    role = forms.ChoiceField(choices=[('', 'Select Role')] + UserProfile.ROLE_CHOICES, required=False)
    permission = forms.ChoiceField(choices=[('', 'Select Permission')] + UserProfile.PERMISSION_CHOICES)
    live_track = forms.ChoiceField(label='Live Track', required=False,
                                   choices=[('', 'Select Live Track')] + UserProfile.LIVE_TRACK_CHOICES)
    checkin_type = forms.ChoiceField(label='Checkin Type', required=False,
                                     choices=[('', 'Select Checkin Type')] + UserProfile.CHECKIN_CHOICES)
    username = forms.CharField(max_length=150, widget=forms.TextInput(attrs={'placeholder': 'Username',
                                                                            'autocomplete': 'off'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'placeholder': 'Password',
                                                                 'autocomplete': 'new-password'}))
    confirm_password = forms.CharField(label='Confirm Password', widget=forms.PasswordInput(
        attrs={'placeholder': 'Confirm Password', 'autocomplete': 'new-password'}))
    is_active = forms.BooleanField(label='Active (can log in)', required=False, initial=True)
    see_phones = forms.BooleanField(label='See full mobile numbers', required=False,
                                    help_text='Off = numbers show as 98••• ••403 (Full access users too).')

    def __init__(self, *args, instance=None, current_user=None, **kwargs):
        """`instance` = the User being edited (None when creating)."""
        self.instance = instance
        self.current_user = current_user
        if instance is not None and 'initial' not in kwargs:
            profile = getattr(instance, 'erp_profile', None)
            kwargs['initial'] = {
                'full_name': instance.get_full_name() or instance.first_name,
                'email': instance.email,
                'username': instance.username,
                'is_active': instance.is_active,
                'permission': (profile.permission if profile else
                               UserProfile.FULL if instance.is_superuser else
                               UserProfile.STAFF if instance.is_staff else ''),
            }
            if profile:
                kwargs['initial']['department'] = profile.department_id
                for name in ('emp_no', 'mobile', 'section', 'role', 'live_track', 'checkin_type', 'see_phones'):
                    kwargs['initial'][name] = getattr(profile, name)
        super().__init__(*args, **kwargs)
        # In-use departments, plus the one this user already has (even if hidden later)
        current = kwargs.get('initial', {}).get('department')
        self.fields['department'].queryset = Department.objects.filter(
            models.Q(is_active=True) | models.Q(pk=current))
        if instance is not None:
            # Editing: leave password blank to keep the old one
            for name in ('password', 'confirm_password'):
                self.fields[name].required = False
                self.fields[name].widget.attrs['placeholder'] = 'Leave blank to keep'
        from ..phones import protect_phones
        protect_phones(self, 'mobile')

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if not re.fullmatch(r'[\w.@+-]+', username):
            raise forms.ValidationError('Use only letters, numbers and @ . + - _ (no spaces).')
        clash = User.objects.filter(username__iexact=username)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError('This username is already taken.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        clash = User.objects.filter(email__iexact=email)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError('Another user already has this email.')
        return email

    def clean_mobile(self):
        mobile = self.cleaned_data['mobile'].strip()
        digits = re.sub(r'\D', '', mobile)
        if not 10 <= len(digits) <= 13:
            raise forms.ValidationError('Enter a valid mobile number (10 digits, country code optional).')
        return mobile

    def clean(self):
        data = super().clean()
        password, confirm = data.get('password'), data.get('confirm_password')
        if password or confirm:
            if password != confirm:
                self.add_error('confirm_password', 'Passwords do not match.')
            else:
                probe = self.instance or User(username=data.get('username', ''), email=data.get('email', ''),
                                              first_name=data.get('full_name', ''))
                try:
                    validate_password(password, probe)
                except forms.ValidationError as e:
                    self.add_error('password', e)
        # Don't let someone lock themselves out
        if self.instance is not None and self.instance == self.current_user:
            if not data.get('is_active'):
                self.add_error('is_active', 'You cannot deactivate your own account.')
            if data.get('permission') and data['permission'] != UserProfile.FULL:
                self.add_error('permission', 'You cannot remove your own full access.')
        return data

    def save(self):
        d = self.cleaned_data
        user = self.instance or User()
        user.username = d['username']
        user.email = d['email']
        user.first_name = d['full_name']
        user.last_name = ''
        user.is_active = d['is_active'] if self.instance is not None else True
        user.is_staff = True  # gives ERP access; the permission decides how much
        if d.get('password'):
            user.set_password(d['password'])
        user.save()

        profile, _ = UserProfile.objects.get_or_create(user=user, defaults={'mobile': d['mobile']})
        profile.department = d.get('department')
        for name in ('emp_no', 'mobile', 'section', 'role', 'permission', 'live_track',
                     'checkin_type'):
            setattr(profile, name, d.get(name) or '')
        profile.see_phones = bool(d.get('see_phones'))
        profile.save()
        return user
