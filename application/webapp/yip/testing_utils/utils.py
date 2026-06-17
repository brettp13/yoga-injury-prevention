"""
Testing utilities and functions
"""


import random
import string

from django.contrib.auth.models import User


def email_generator(size=6, chars=string.ascii_uppercase + string.digits):
    """
    Generate a random email
    """
    email = ''.join(random.choice(chars) for _ in range(size)) + '@gmail.com'
    return email.lower()

def password_generator(size=8, chars=string.ascii_uppercase + string.digits):
    """
    Generate a random password
    """
    return ''.join(random.choice(chars) for _ in range(size))

def create_test_user(email=None, password=None):
    """
    Create a test user
    """
    if email:
        email = email
    else:
        email = email_generator()

    if password:
        password = password
    else:
        password = password_generator()

    test_user = User.objects.create(email=email, username=email)
    test_user.set_password(password)
    test_user.save()
    return test_user

def print_response_info(response, test_name=None):
    """
    Format and print test response
    """
    if test_name:
        print('TEST NAME: %s' % test_name)

    print('Response status code: \t %d' % response.status_code)
    print('Response JSON content:')
    print(response.content)
    print('\n')

