FROM python:3.10

WORKDIR /app

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY . .

ENV FLASK_APP=external_recommendation.py

EXPOSE 5005

CMD ["python", "external_recommendation.py"]
