from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from .forms import NoticeForm
from .models import (
    College,
    ContactMessage,
    Notice,
    StudentBranch,
    StudentSemester,
    StudentProfile,
)


class NoticeBoardTests(TestCase):
    def setUp(self):
        self.media_settings = override_settings(
            STORAGES={
                'default': {
                    'BACKEND': 'django.core.files.storage.InMemoryStorage',
                },
                'staticfiles': {
                    'BACKEND': (
                        'django.contrib.staticfiles.storage.StaticFilesStorage'
                    ),
                },
            },
        )
        self.media_settings.enable()
        user_model = get_user_model()
        self.admin = user_model.objects.create_user(
            username='board-admin',
            email='admin@example.com',
            password='test-admin-password-91',
            is_staff=True,
        )
        self.student = user_model.objects.create_user(
            username='student',
            email='student@gmail.com',
            password='test-student-password-91',
        )
        self.college = College.objects.create(
            name='Example College',
            code='EXAMPLE',
        )
        StudentProfile.objects.create(
            user=self.student,
            college_name=self.college.name,
            college=self.college,
            mobile_number='+1 555-123-4567',
            branch=StudentBranch.CSE,
        )

    def tearDown(self):
        self.media_settings.disable()

    def create_notice(self, **overrides):
        values = {
            'title': 'Campus update',
            'description': 'A message for students.',
            'category': Notice.Category.GENERAL,
            'college': self.college,
            'is_published': True,
        }
        values.update(overrides)
        return Notice.objects.create(**values)

    def pdf_upload(self, name='notice.pdf', content=b'%PDF-1.4\ncollege notice'):
        return SimpleUploadedFile(name, content, content_type='application/pdf')

    def test_homepage_loads_and_only_counts_current_public_notices(self):
        self.create_notice(title='Visible update')
        self.create_notice(title='Hidden draft', is_published=False)
        self.create_notice(
            title='Expired update',
            expiry_date=timezone.localdate() - timedelta(days=1),
        )
        self.client.force_login(self.student)

        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Visible update')
        self.assertNotContains(response, 'Hidden draft')
        self.assertNotContains(response, 'Expired update')
        self.assertEqual(response.context['notice_count'], 1)

    def test_all_requested_categories_are_available(self):
        expected = {
            'Examination',
            'Results',
            'Events',
            'Holidays',
            'Admissions',
            'Sports',
            'Placement',
            'General',
            'Scholarships',
            'Time Table',
        }
        self.assertEqual(set(Notice.Category.values), expected)

        self.client.force_login(self.student)
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        for category in expected:
            with self.subTest(category=category):
                self.assertContains(response, category)

    def test_student_branches_are_limited_to_supported_options(self):
        response = self.client.get(reverse('student_register'))
        self.assertContains(response, 'value="CSE"')
        self.assertContains(response, 'value="IT"')
        self.assertContains(response, 'value="BCA"')
        self.assertContains(response, 'value="ECE"')

        invalid_response = self.client.post(reverse('student_register'), {
            'full_name': 'Invalid Student',
            'email': 'unsupported-branch@gmail.com',
            'college_code': self.college.code,
            'password1': 'Strong-Pass-723!',
            'password2': 'Strong-Pass-723!',
            'mobile_number': '+1 555-765-4321',
            'branch': 'ADMIN',
            'semester': StudentSemester.SEMESTER_2,
        })
        self.assertEqual(invalid_response.status_code, 200)
        self.assertFalse(
            get_user_model().objects.filter(
                email='unsupported-branch@gmail.com',
            ).exists(),
        )

    def test_notice_list_search_and_category_filters(self):
        self.create_notice(
            title='Midterm schedule',
            description='Bring your student card.',
            category=Notice.Category.EXAMINATION,
        )
        self.create_notice(
            title='Annual sports meet',
            category=Notice.Category.SPORTS,
        )
        self.client.force_login(self.student)

        search_response = self.client.get(
            reverse('notice_list'),
            {'q': 'student card'},
        )
        category_response = self.client.get(
            reverse('notice_list'),
            {'category': Notice.Category.SPORTS},
        )

        self.assertContains(search_response, 'Midterm schedule')
        self.assertNotContains(search_response, 'Annual sports meet')
        self.assertContains(category_response, 'Annual sports meet')
        self.assertNotContains(category_response, 'Midterm schedule')

    def test_students_only_see_their_branch_and_all_branch_notices(self):
        cse_notice = self.create_notice(
            title='CSE lab schedule',
            target_branch=StudentBranch.CSE,
        )
        self.create_notice(
            title='IT lab schedule',
            target_branch=StudentBranch.IT,
        )
        all_branches_notice = self.create_notice(
            title='College holiday',
            target_branch='ALL',
        )
        self.client.force_login(self.student)

        list_response = self.client.get(reverse('notice_list'))
        home_response = self.client.get(reverse('home'))
        self.assertContains(list_response, cse_notice.title)
        self.assertContains(list_response, all_branches_notice.title)
        self.assertNotContains(list_response, 'IT lab schedule')
        self.assertContains(home_response, cse_notice.title)
        self.assertNotContains(home_response, 'IT lab schedule')

        it_user = get_user_model().objects.create_user(
            username='it-student',
            password='test-it-password-91',
        )
        StudentProfile.objects.create(
            user=it_user,
            college_name=self.college.name,
            college=self.college,
            mobile_number='+1 555-987-6543',
            branch=StudentBranch.IT,
        )
        self.client.force_login(it_user)
        it_list_response = self.client.get(reverse('notice_list'))
        self.assertContains(it_list_response, 'IT lab schedule')
        self.assertContains(it_list_response, all_branches_notice.title)
        self.assertNotContains(it_list_response, cse_notice.title)
        self.assertEqual(
            self.client.get(
                reverse('notice_detail', args=[cse_notice.pk]),
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse('download_notice_pdf', args=[cse_notice.pk]),
            ).status_code,
            404,
        )

        self.client.force_login(self.admin)
        admin_list_response = self.client.get(reverse('notice_list'))
        self.assertContains(admin_list_response, cse_notice.title)
        self.assertContains(admin_list_response, 'IT lab schedule')

    def test_notice_detail_and_pdf_download(self):
        notice = self.create_notice(pdf_file=self.pdf_upload())
        self.client.force_login(self.student)

        detail_response = self.client.get(
            reverse('notice_detail', args=[notice.pk]),
        )
        download_response = self.client.get(
            reverse('download_notice_pdf', args=[notice.pk]),
        )

        self.assertContains(detail_response, notice.title)
        self.assertEqual(download_response.status_code, 200)
        self.assertEqual(
            download_response['Content-Type'],
            'application/pdf',
        )
        self.assertIn('attachment', download_response['Content-Disposition'])
        downloaded_pdf = b''.join(download_response.streaming_content)
        download_response.close()
        self.assertEqual(downloaded_pdf, b'%PDF-1.4\ncollege notice')

    def test_unpublished_and_expired_notices_are_not_public(self):
        draft = self.create_notice(is_published=False)
        expired = self.create_notice(
            expiry_date=timezone.localdate() - timedelta(days=1),
        )
        self.client.force_login(self.student)

        for notice in (draft, expired):
            response = self.client.get(
                reverse('notice_detail', args=[notice.pk]),
            )
            self.assertEqual(response.status_code, 404)

    def test_anonymous_users_must_register_or_log_in_to_view_notices(self):
        notice = self.create_notice(title='Members-only notice')

        home_response = self.client.get(reverse('home'))
        self.assertEqual(home_response.status_code, 200)
        self.assertContains(home_response, 'Create student account')
        self.assertContains(home_response, 'Student / User Portal')
        self.assertContains(home_response, f'href="{reverse("admin_login")}"')
        self.assertContains(home_response, f'href="{reverse("admin_register")}"')
        self.assertNotContains(home_response, 'FOR COLLEGE STAFF')
        self.assertNotContains(home_response, notice.title)

        list_response = self.client.get(reverse('notice_list'))
        self.assertRedirects(
            list_response,
            f'{reverse("student_login")}?next={reverse("notice_list")}',
        )
        detail_response = self.client.get(
            reverse('notice_detail', args=[notice.pk]),
        )
        self.assertRedirects(
            detail_response,
            f'{reverse("student_login")}?next={reverse("notice_detail", args=[notice.pk])}',
        )

    def test_student_registration_saves_college_mobile_and_branch(self):
        response = self.client.post(reverse('student_register'), {
            'full_name': 'New Student',
            'email': 'new-student@gmail.com',
            'college_code': self.college.code,
            'password1': 'Strong-Pass-723!',
            'password2': 'Strong-Pass-723!',
            'mobile_number': '+1 555-765-4321',
            'branch': StudentBranch.IT,
            'semester': StudentSemester.SEMESTER_4,
        })

        user = get_user_model().objects.get(email='new-student@gmail.com')
        profile = user.student_profile
        self.assertRedirects(response, reverse('notice_list'))
        self.assertEqual(profile.college_name, self.college.name)
        self.assertEqual(profile.college, self.college)
        self.assertEqual(profile.full_name, 'New Student')
        self.assertEqual(profile.mobile_number, '+1 555-765-4321')
        self.assertEqual(profile.branch, StudentBranch.IT)
        self.assertEqual(profile.semester, StudentSemester.SEMESTER_4)
        self.assertFalse(user.is_staff)
        self.assertIn('_auth_user_id', self.client.session)
        notice = self.create_notice(
            title='Student-only announcement',
            college=profile.college,
        )
        self.assertContains(
            self.client.get(reverse('notice_list')),
            notice.title,
        )

    def test_password_reset_sends_secure_link_only_to_active_student(self):
        reset_url = reverse('password_reset')
        response = self.client.post(reset_url, {
            'email': 'STUDENT@gmail.com',
        })

        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        reset_link = next(
            line.strip()
            for line in mail.outbox[0].body.splitlines()
            if '/student/reset/' in line
        )
        confirm_page = self.client.get(reset_link, follow=True)
        self.assertTrue(confirm_page.context['validlink'])
        confirm_path = confirm_page.request['PATH_INFO']

        weak_password_response = self.client.post(confirm_path, {
            'new_password1': 'password',
            'new_password2': 'password',
        })
        self.assertEqual(weak_password_response.status_code, 200)
        self.assertFalse(self.student.check_password('password'))

        response = self.client.post(confirm_path, {
            'new_password1': 'Another-Strong-Pass-723!',
            'new_password2': 'Another-Strong-Pass-723!',
        })
        self.assertRedirects(
            response,
            reverse('password_reset_complete'),
        )
        self.student.refresh_from_db()
        self.assertTrue(
            self.student.check_password('Another-Strong-Pass-723!'),
        )
        self.assertFalse(
            self.client.get(reset_link, follow=True).context['validlink'],
        )

    def test_password_reset_does_not_disclose_unknown_or_nonstudent_email(self):
        staff_user = get_user_model().objects.create_user(
            username='staff-with-email',
            email='staff@gmail.com',
            password='test-staff-password-91',
            is_staff=True,
        )
        inactive_student = get_user_model().objects.create_user(
            username='inactive-student',
            email='inactive@gmail.com',
            password='test-inactive-password-91',
            is_active=False,
        )
        StudentProfile.objects.create(
            user=inactive_student,
            college_name=self.college.name,
            college=self.college,
            mobile_number='+1 555-765-4321',
            branch=StudentBranch.CSE,
        )

        responses = [
            self.client.post(reverse('password_reset'), {'email': email})
            for email in (
                'unknown@gmail.com',
                staff_user.email,
                inactive_student.email,
            )
        ]

        for response in responses:
            self.assertRedirects(
                response,
                reverse('password_reset_done'),
            )
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(
            [response.content for response in responses],
            [responses[0].content] * len(responses),
        )

    def test_student_password_reset_url_has_one_consistent_name(self):
        from .urls import urlpatterns

        reset_patterns = [
            pattern for pattern in urlpatterns
            if str(pattern.pattern) == 'student/password-reset/'
        ]
        self.assertEqual(len(reset_patterns), 1)
        self.assertEqual(reset_patterns[0].name, 'password_reset')
        with self.assertRaises(NoReverseMatch):
            reverse('student_password_reset')

    def test_registration_requests_gmail_and_college_code(self):
        response = self.client.get(reverse('student_register'))
        self.assertContains(response, 'Your Gmail address')
        self.assertContains(response, 'Enter your college code')
        self.assertContains(response, 'Semester 1')
        self.assertNotContains(response, 'Your college name')
        login_response = self.client.get(reverse('student_login'))
        self.assertContains(login_response, reverse('password_reset'))

    def test_student_registration_requires_valid_mobile_and_matching_passwords(self):
        response = self.client.post(reverse('student_register'), {
            'full_name': 'Invalid Student',
            'email': 'invalid-student@gmail.com',
            'college_code': self.college.code,
            'password1': 'Strong-Pass-723!',
            'password2': 'Different-Pass-723!',
            'mobile_number': 'not-a-phone-number',
            'branch': StudentBranch.IT,
            'semester': StudentSemester.SEMESTER_2,
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            get_user_model().objects.filter(
                email='invalid-student@gmail.com',
            ).exists(),
        )
        self.assertContains(response, 'Enter a valid mobile number.')

    def test_student_gmail_cannot_be_reused_across_colleges(self):
        second_college = College.objects.create(
            name='Second College',
            code='SECOND',
        )
        signup_url = reverse('student_register')
        signup_data = {
            'full_name': 'Shared Student',
            'email': 'shared@gmail.com',
            'password1': 'Strong-Pass-723!',
            'password2': 'Strong-Pass-723!',
            'mobile_number': '+1 555-765-4321',
            'branch': StudentBranch.IT,
            'semester': StudentSemester.SEMESTER_4,
        }

        first_response = self.client.post(signup_url, {
            **signup_data,
            'college_code': self.college.code,
        })
        self.assertRedirects(first_response, reverse('notice_list'))

        self.client.logout()
        second_response = self.client.post(signup_url, {
            **signup_data,
            'college_code': second_college.code,
        })
        self.assertEqual(second_response.status_code, 200)
        self.assertContains(
            second_response,
            'This email is already registered. Please login instead.',
        )
        self.assertEqual(
            get_user_model().objects.filter(email='shared@gmail.com').count(),
            1,
        )

    def test_student_gmail_cannot_be_reused_within_same_college(self):
        signup_url = reverse('student_register')
        signup_data = {
            'full_name': 'Duplicate Student',
            'email': 'duplicate@gmail.com',
            'college_code': self.college.code,
            'password1': 'Strong-Pass-723!',
            'password2': 'Strong-Pass-723!',
            'mobile_number': '+1 555-765-4321',
            'branch': StudentBranch.IT,
            'semester': StudentSemester.SEMESTER_4,
        }
        self.client.post(signup_url, signup_data)
        self.client.logout()

        response = self.client.post(signup_url, signup_data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            'This email is already registered. Please login instead.',
        )
        self.assertEqual(
            get_user_model().objects.filter(
                email='duplicate@gmail.com',
            ).count(),
            1,
        )

    def test_permanent_account_deletion_removes_profile_and_allows_reregistration(self):
        signup_url = reverse('student_register')
        signup_data = {
            'full_name': 'Original Student',
            'email': 'reusable@gmail.com',
            'college_code': self.college.code,
            'password1': 'Strong-Pass-723!',
            'password2': 'Strong-Pass-723!',
            'mobile_number': '+1 555-765-4321',
            'branch': StudentBranch.CSE,
            'semester': StudentSemester.SEMESTER_2,
        }
        response = self.client.post(signup_url, signup_data)
        self.assertRedirects(response, reverse('notice_list'))

        original_user = get_user_model().objects.get(
            email='reusable@gmail.com',
        )
        original_profile_pk = original_user.student_profile.pk
        notice = self.create_notice(title='Preserved notice')

        delete_response = self.client.post(
            reverse('delete_student_account'),
        )
        self.assertRedirects(delete_response, reverse('student_register'))
        self.assertFalse(
            get_user_model().objects.filter(pk=original_user.pk).exists(),
        )
        self.assertFalse(
            StudentProfile.objects.filter(pk=original_profile_pk).exists(),
        )
        self.assertTrue(Notice.objects.filter(pk=notice.pk).exists())
        self.assertTrue(College.objects.filter(pk=self.college.pk).exists())

        reregister_response = self.client.post(signup_url, {
            **signup_data,
            'full_name': 'Replacement Student',
            'password1': 'Replacement-Pass-723!',
            'password2': 'Replacement-Pass-723!',
        })
        self.assertRedirects(reregister_response, reverse('notice_list'))
        replacement = get_user_model().objects.get(
            email='reusable@gmail.com',
        )
        self.assertNotEqual(replacement.pk, original_user.pk)
        self.assertEqual(
            replacement.student_profile.full_name,
            'Replacement Student',
        )
        self.assertTrue(replacement.check_password('Replacement-Pass-723!'))

    def test_student_login_page_shows_requested_controls(self):
        response = self.client.get(reverse('student_login'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Campus Notice Board')
        self.assertContains(response, 'Student Login Portal')
        self.assertContains(response, 'College Code')
        self.assertContains(response, 'Gmail address')
        self.assertContains(response, 'Remember me')
        self.assertContains(response, 'Forgot password?')
        self.assertContains(response, 'Register here')
        self.assertContains(response, 'id="togglePassword"')

    def test_admin_can_switch_to_student_account_from_student_login(self):
        self.client.force_login(self.admin)

        login_page = self.client.get(reverse('student_login'))
        self.assertEqual(login_page.status_code, 200)
        self.assertContains(login_page, 'Student Login Portal')

        response = self.client.post(reverse('student_login'), {
            'college_code': self.college.code,
            'username': self.student.username,
            'password': 'test-student-password-91',
        })

        self.assertRedirects(response, reverse('notice_list'))
        self.assertEqual(
            str(self.client.session['_auth_user_id']),
            str(self.student.pk),
        )

    def test_authenticated_homepage_and_navigation_are_role_specific(self):
        self.client.force_login(self.student)
        student_home = self.client.get(reverse('home'))

        self.assertContains(student_home, 'Student Notice Board')
        self.assertContains(student_home, 'Notice board')
        self.assertNotContains(student_home, 'Admin Login')
        self.assertNotContains(student_home, 'FOR COLLEGE STAFF')

        self.client.force_login(self.admin)
        admin_home = self.client.get(reverse('home'))
        self.assertRedirects(admin_home, reverse('admin_dashboard'))
        admin_home = self.client.get(reverse('admin_dashboard'))

        self.assertContains(admin_home, 'Dashboard')
        self.assertNotContains(admin_home, 'Student Notice Board')
        self.assertNotContains(admin_home, '>Notice board</a>')
        self.assertNotContains(admin_home, 'Admin Login')

    def test_student_login_validates_college_and_student_logout_requires_post(self):
        admin_response = self.client.post(reverse('student_login'), {
            'college_code': self.college.code,
            'username': self.admin.username,
            'password': 'test-admin-password-91',
        })
        self.assertEqual(admin_response.status_code, 200)
        self.assertContains(admin_response, 'college code, Gmail address, or password is incorrect')
        self.assertNotIn('_auth_user_id', self.client.session)

        wrong_college_response = self.client.post(reverse('student_login'), {
            'college_code': 'OTHER-COLLEGE',
            'username': self.student.username,
            'password': 'test-student-password-91',
        })
        self.assertEqual(wrong_college_response.status_code, 200)
        self.assertContains(wrong_college_response, 'college code, Gmail address, or password is incorrect')
        self.assertNotIn('_auth_user_id', self.client.session)

        other_college = College.objects.create(
            name='Other College',
            code='OTHER',
        )
        matching_credentials_wrong_college = self.client.post(
            reverse('student_login'),
            {
                'college_code': other_college.code,
                'username': self.student.username,
                'password': 'test-student-password-91',
            },
        )
        self.assertContains(
            matching_credentials_wrong_college,
            'college code, Gmail address, or password is incorrect',
        )
        self.assertNotIn('_auth_user_id', self.client.session)

        wrong_password_response = self.client.post(reverse('student_login'), {
            'college_code': self.college.code,
            'username': self.student.username,
            'password': 'incorrect-password',
        })
        self.assertContains(
            wrong_password_response,
            'college code, Gmail address, or password is incorrect',
        )
        self.assertNotIn('_auth_user_id', self.client.session)

        login_response = self.client.post(reverse('student_login'), {
            'college_code': 'example',
            'username': self.student.username,
            'password': 'test-student-password-91',
            'remember_me': 'on',
        })
        self.assertRedirects(login_response, reverse('notice_list'))
        self.assertFalse(self.client.session.get_expire_at_browser_close())
        self.assertEqual(
            self.client.get(reverse('student_logout')).status_code,
            405,
        )
        self.assertEqual(
            self.client.post(reverse('student_logout')).status_code,
            302,
        )

    def test_student_login_without_remember_me_uses_browser_session(self):
        response = self.client.post(reverse('student_login'), {
            'college_code': self.college.code,
            'username': self.student.username,
            'password': 'test-student-password-91',
        })

        self.assertRedirects(response, reverse('notice_list'))
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_students_cannot_access_another_colleges_notices(self):
        other_college = College.objects.create(
            name='Other College',
            code='OTHER',
        )
        notice = self.create_notice(
            title='Other college notice',
            college=other_college,
            pdf_file=self.pdf_upload(),
        )
        self.client.force_login(self.student)

        self.assertNotContains(
            self.client.get(reverse('notice_list')),
            notice.title,
        )
        self.assertEqual(
            self.client.get(reverse('notice_detail', args=[notice.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse('download_notice_pdf', args=[notice.pk]),
            ).status_code,
            404,
        )

    def test_admin_login_authenticates_staff_and_rejects_student(self):
        response = self.client.post(reverse('admin_login'), {
            'email': self.admin.email,
            'password': 'test-admin-password-91',
        })
        self.assertRedirects(response, reverse('admin_dashboard'))

        self.client.logout()
        response = self.client.post(reverse('admin_login'), {
            'email': self.student.email,
            'password': 'test-student-password-91',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'does not have administrator access')
        self.assertNotIn('_auth_user_id', self.client.session)

    @override_settings(ADMIN_SIGNUP_CODE='test-signup-code')
    def test_admin_signup_requires_code_and_creates_staff_account(self):
        signup_url = reverse('admin_register')
        signup_page = self.client.get(signup_url)
        self.assertEqual(signup_page.status_code, 200)
        self.assertEqual(
            list(signup_page.context['form'].fields),
            ['full_name', 'email', 'password', 'signup_code'],
        )
        self.assertNotContains(signup_page, 'test-signup-code')

        signup_data = {
            'full_name': 'New Administrator',
            'email': 'new-admin@example.com',
            'password': 'Strong-Pass-723!',
            'signup_code': 'test-signup-code',
        }

        missing_code_response = self.client.post(
            signup_url,
            {
                key: value
                for key, value in signup_data.items()
                if key != 'signup_code'
            },
        )
        self.assertEqual(missing_code_response.status_code, 200)

        invalid_response = self.client.post(
            signup_url,
            {**signup_data, 'signup_code': 'wrong-code'},
        )
        self.assertEqual(invalid_response.status_code, 200)
        self.assertContains(invalid_response, 'admin secret code is incorrect')
        self.assertNotIn('_auth_user_id', self.client.session)

        response = self.client.post(
            signup_url,
            signup_data,
            follow=True,
        )
        self.assertRedirects(response, reverse('admin_login'))
        self.assertContains(
            response,
            'Administrator account created. Please sign in.',
        )
        admin = get_user_model().objects.get(email='new-admin@example.com')
        self.assertEqual(admin.first_name, 'New Administrator')
        self.assertTrue(admin.is_staff)
        self.assertFalse(admin.is_superuser)
        self.assertTrue(admin.check_password('Strong-Pass-723!'))
        self.assertNotIn('_auth_user_id', self.client.session)

        login_response = self.client.post(reverse('admin_login'), {
            'email': 'new-admin@example.com',
            'password': 'Strong-Pass-723!',
        })
        self.assertRedirects(login_response, reverse('admin_dashboard'))
        self.assertEqual(
            str(admin.pk),
            self.client.session['_auth_user_id'],
        )

    @override_settings(ADMIN_SIGNUP_CODE='test-signup-code')
    def test_admin_signup_rejects_duplicate_invalid_and_empty_fields(self):
        signup_url = reverse('admin_register')
        signup_data = {
            'full_name': 'Another Administrator',
            'email': 'admin@example.com',
            'password': 'Strong-Pass-723!',
            'signup_code': 'test-signup-code',
        }

        duplicate_response = self.client.post(signup_url, signup_data)
        self.assertEqual(duplicate_response.status_code, 200)
        self.assertContains(duplicate_response, 'email address is already registered')
        self.assertNotContains(duplicate_response, 'test-signup-code')

        invalid_response = self.client.post(
            signup_url,
            {**signup_data, 'email': 'not-an-email'},
        )
        self.assertEqual(invalid_response.status_code, 200)
        self.assertContains(invalid_response, 'Enter a valid email address')

        empty_response = self.client.post(signup_url, {})
        self.assertEqual(empty_response.status_code, 200)
        self.assertContains(empty_response, 'This field is required')
        self.assertEqual(
            get_user_model().objects.filter(is_staff=True).count(),
            1,
        )

    @override_settings(ADMIN_SIGNUP_CODE='test-signup-code')
    def test_student_cannot_open_admin_signup(self):
        self.client.force_login(self.student)
        response = self.client.get(
            reverse('admin_register'),
            follow=True,
        )
        self.assertEqual(
            response.redirect_chain,
            [(reverse('notice_list'), 302)],
        )
        self.assertContains(
            response,
            'Student accounts cannot register administrator accounts.',
        )

    @override_settings(ADMIN_SIGNUP_CODE=None)
    def test_admin_signup_is_disabled_without_configured_secret(self):
        signup_url = reverse('admin_register')
        response = self.client.get(signup_url)
        self.assertEqual(response.status_code, 503)
        self.assertContains(
            response,
            'Admin registration is unavailable',
            status_code=503,
        )
        response = self.client.post(signup_url, {
            'full_name': 'Unconfigured Admin',
            'email': 'unconfigured-admin@example.com',
            'password': 'Strong-Pass-723!',
            'signup_code': 'anything',
        })
        self.assertEqual(response.status_code, 503)
        self.assertFalse(
            get_user_model().objects.filter(
                email='unconfigured-admin@example.com',
            ).exists(),
        )
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(reverse('admin_login')).status_code,
            302,
        )

    def test_admin_pages_require_staff_and_logout_requires_post(self):
        dashboard_url = reverse('admin_dashboard')
        response = self.client.get(dashboard_url)
        self.assertRedirects(
            response,
            f'{reverse("admin_login")}?next={dashboard_url}',
        )

        self.client.force_login(self.student)
        response = self.client.get(dashboard_url)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            response['Location'].startswith(reverse('admin_login')),
        )
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(reverse('admin_logout')).status_code,
            405,
        )
        self.assertEqual(
            self.client.post(reverse('admin_logout')).status_code,
            302,
        )

    def test_dashboard_counts_notices_and_management_forms_render(self):
        active = self.create_notice(title='Current notice')
        self.create_notice(
            title='Unpublished notice',
            is_published=False,
        )
        self.create_notice(
            title='Expired notice',
            expiry_date=timezone.localdate() - timedelta(days=1),
        )
        self.client.force_login(self.admin)

        dashboard = self.client.get(reverse('admin_dashboard'))
        add_form = self.client.get(reverse('add_notice'))
        edit_form = self.client.get(
            reverse('edit_notice', args=[active.pk]),
        )

        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.context['total_notices'], 3)
        self.assertEqual(dashboard.context['published_count'], 2)
        self.assertEqual(dashboard.context['expired_count'], 1)
        self.assertEqual(add_form.status_code, 200)
        self.assertContains(add_form, 'Save notice')
        self.assertEqual(edit_form.status_code, 200)
        self.assertContains(edit_form, 'Current notice')

    def test_admin_can_add_and_edit_notice(self):
        self.client.force_login(self.admin)
        uploaded_pdf = self.pdf_upload()
        add_response = self.client.post(reverse('add_notice'), {
            'title': 'Exam timetable',
            'description': 'Read the attached timetable.',
            'category': Notice.Category.EXAMINATION,
            'college': self.college.pk,
            'target_branch': StudentBranch.CSE,
            'is_important': 'on',
            'is_published': 'on',
            'pdf_file': uploaded_pdf,
        })
        uploaded_pdf.close()

        self.assertRedirects(add_response, reverse('admin_dashboard'))
        notice = Notice.objects.get(title='Exam timetable')
        self.assertTrue(notice.is_published)
        self.assertTrue(notice.is_important)
        self.assertTrue(notice.pdf_file.name.endswith('.pdf'))

        edit_response = self.client.post(
            reverse('edit_notice', args=[notice.pk]),
            {
                'title': 'Updated exam timetable',
                'description': 'The schedule has changed.',
                'category': Notice.Category.EXAMINATION,
                'college': self.college.pk,
                'target_branch': 'ALL',
                'expiry_date': '',
                'is_published': 'on',
            },
        )
        notice.refresh_from_db()
        self.assertRedirects(edit_response, reverse('admin_dashboard'))
        self.assertEqual(notice.title, 'Updated exam timetable')
        self.assertFalse(notice.is_important)

    def test_admin_delete_requires_confirmation_post(self):
        self.client.force_login(self.admin)
        notice = self.create_notice()

        confirmation = self.client.get(
            reverse('delete_notice', args=[notice.pk]),
        )
        self.assertEqual(confirmation.status_code, 200)
        self.assertTrue(Notice.objects.filter(pk=notice.pk).exists())

        response = self.client.post(
            reverse('delete_notice', args=[notice.pk]),
        )
        self.assertRedirects(response, reverse('admin_dashboard'))
        self.assertFalse(Notice.objects.filter(pk=notice.pk).exists())

    def test_pdf_upload_validation(self):
        valid_form = NoticeForm(data={
            'title': 'PDF notice',
            'description': 'Valid PDF content.',
            'category': Notice.Category.GENERAL,
            'college': self.college.pk,
            'target_branch': 'ALL',
            'is_published': 'on',
        }, files={'pdf_file': self.pdf_upload()})
        self.assertTrue(valid_form.is_valid(), valid_form.errors)

        invalid_form = NoticeForm(data={
            'title': 'Not a PDF',
            'description': 'Invalid document.',
            'category': Notice.Category.GENERAL,
            'college': self.college.pk,
            'target_branch': 'ALL',
        }, files={
            'pdf_file': self.pdf_upload(content=b'not a PDF document'),
        })
        self.assertFalse(invalid_form.is_valid())
        self.assertIn('pdf_file', invalid_form.errors)

        oversized_form = NoticeForm(data={
            'title': 'Large PDF',
            'description': 'Too large.',
            'category': Notice.Category.GENERAL,
            'college': self.college.pk,
            'target_branch': 'ALL',
        }, files={
            'pdf_file': self.pdf_upload(
                content=b'%PDF-' + b'x' * (10 * 1024 * 1024),
            ),
        })
        self.assertFalse(oversized_form.is_valid())
        self.assertIn('pdf_file', oversized_form.errors)

    def test_about_page_and_contact_message_submission(self):
        about_response = self.client.get(reverse('about'))
        contact_response = self.client.get(reverse('contact'))
        self.assertContains(about_response, 'Campus')
        self.assertEqual(contact_response.status_code, 200)

        response = self.client.post(reverse('contact'), {
            'name': 'Student Visitor',
            'email': 'student@example.com',
            'subject': 'Notice board question',
            'message': 'Where can I find the latest timetable?',
        })

        self.assertRedirects(response, reverse('contact'))
        inquiry = ContactMessage.objects.get()
        self.assertEqual(inquiry.name, 'Student Visitor')
        self.assertFalse(inquiry.is_read)
