import json
import pika

from utils.utils import create_email_wrapper


@create_email_wrapper
def create_email(recipient, subject, body, email_type):
    """
    Add an email to the emails_to_send_queue
    """
    email = {
                'recipient': recipient,
                'subject': subject,
                'body': body,
                'email_type': email_type
            }

    connection = pika.BlockingConnection(
        pika.ConnectionParameters(host='rabbitmq')
    )

    channel = connection.channel()
    channel.queue_declare(queue='emails_to_send', durable=True)

    channel.basic_publish(
       exchange='',
       routing_key='emails_to_send',
       body=json.dumps(email),
       properties=pika.BasicProperties(delivery_mode=2)
    )

    connection.close()