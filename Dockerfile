# Base Python image
FROM python:3.10-slim

# Set work directory
WORKDIR /app

# Install system deps
RUN apt-get update && apt-get install -y build-essential

# Copy requirements and install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy code
COPY . .

# Run pipeline by default
CMD ["python", "driver.py"]
