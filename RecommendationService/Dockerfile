FROM python:3.10

WORKDIR /app

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY . .

ENV FLASK_APP=recommendation.py

EXPOSE 5004

CMD ["python", "recommendation.py"]
