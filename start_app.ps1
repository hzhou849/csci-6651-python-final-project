# Simple startup script

.\.venv\Scripts\Activate
python manage.py makemigrations
python manage.py migrate
python manage.py runserver