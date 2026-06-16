from app import app
from models import Category, Course, Image, User, db


def seed():
    with app.app_context():
        db.create_all()

        if not db.session.execute(db.select(Category).filter_by(name='Программирование')).scalar():
            db.session.add_all([
                Category(name='Программирование'),
                Category(name='Математика'),
                Category(name='Языкознание'),
            ])
            db.session.commit()

        user = db.session.execute(db.select(User).filter_by(login='user')).scalar()
        if not user:
            user = User(first_name='Иван', last_name='Иванов', middle_name='Иванович', login='user')
            user.set_password('qwerty')
            db.session.add(user)
            db.session.commit()

        image = db.session.get(Image, 'demo-bg')
        if not image:
            image = Image(
                id='demo-bg',
                file_name='demo-bg.png',
                mime_type='image/png',
                md5_hash='demo-bg',
                object_type='course',
            )
            db.session.add(image)
            db.session.commit()

        category = db.session.execute(db.select(Category).filter_by(name='Программирование')).scalar()
        course = db.session.execute(db.select(Course).filter_by(name='Основы Flask')).scalar()
        if not course:
            db.session.add(Course(
                name='Основы Flask',
                short_desc='Демонстрационный курс для проверки отзывов.',
                full_desc='Курс показывает работу образовательного портала и формы отзывов.',
                category_id=category.id,
                author_id=user.id,
                background_image_id=image.id,
            ))
            db.session.commit()


if __name__ == '__main__':
    seed()
    print('Demo data created.')
