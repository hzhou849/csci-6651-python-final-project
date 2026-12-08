# CSCI 6651 - Python Final Project

## Table of Contents:
1. [About](#about)
2. [Build instructions](#build-instructions)


## About
Placeholder

### Modules used:
**yFinance:** retrieve financial data  
**pandas:** data management with frames  
**streamlit:**  web interface  
```python -m pip install yfinance pandas matplotlib streamlit```


## Build Instructions
 To install requirements.txt
```py
python -m pip install -r requirements.txt
```


## Run instructions

1. Refresh migrations:
```py
 python manage.py makemigrations
 python manage.py migrate
```
2. Start the server:
```py
python manage.py runserver
```
3. Open the local link ```127.0.0.1:<port>``` in browser
