from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from backend.models import Company, Tax, Product, Quote, QuoteItem, Coustomer, UserPreferences
from decimal import Decimal
import random
from datetime import datetime, timedelta
from django.utils import timezone


class Command(BaseCommand):
    help = 'Populate the database with sample data for development'

    def add_arguments(self, parser):
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Clear existing data before populating',
        )
        parser.add_argument(
            '--companies',
            type=int,
            default=5,
            help='Number of companies to create (default: 5)',
        )
        parser.add_argument(
            '--customers',
            type=int,
            default=25,
            help='Number of customers to create (default: 25)',
        )
        parser.add_argument(
            '--products',
            type=int,
            default=50,
            help='Number of products to create (default: 50)',
        )
        parser.add_argument(
            '--quotes',
            type=int,
            default=30,
            help='Number of quotes to create (default: 30)',
        )

    def handle(self, *args, **options):
        if options['clear']:
            self.stdout.write(self.style.WARNING('Clearing existing data...'))
            self.clear_data()

        self.stdout.write(self.style.SUCCESS('Starting data population...'))
        
        # Create admin user if not exists
        self.create_admin_user()
        
        # Create sample data
        companies = self.create_companies(options['companies'])
        taxes = self.create_taxes()
        customers = self.create_customers(options['customers'])
        products = self.create_products(options['products'])
        quotes = self.create_quotes(options['quotes'], companies, customers, products, taxes)

        self.stdout.write(
            self.style.SUCCESS(
                f'\nSuccessfully populated database with:\n'
                f'- {len(companies)} companies\n'
                f'- {len(taxes)} tax profiles\n'
                f'- {len(customers)} customers\n'
                f'- {len(products)} products\n'
                f'- {len(quotes)} quotes\n'
            )
        )

    def clear_data(self):
        """Clear existing data"""
        QuoteItem.objects.all().delete()
        Quote.objects.all().delete()
        Product.objects.all().delete()
        Coustomer.objects.all().delete()
        Tax.objects.all().delete()
        Company.objects.all().delete()
        UserPreferences.objects.all().delete()
        self.stdout.write(self.style.SUCCESS('Existing data cleared.'))

    def create_admin_user(self):
        """Create admin user if not exists"""
        if not User.objects.filter(username='admin').exists():
            admin_user = User.objects.create_superuser(
                username='admin',
                email='admin@example.com',
                password='admin123'
            )
            # Create user preferences
            UserPreferences.objects.create(
                user=admin_user,
                google_api_key='your-google-api-key-here'
            )
            self.stdout.write(self.style.SUCCESS('Admin user created (username: admin, password: admin123)'))

    def create_companies(self, count):
        """Create sample companies"""
        companies_data = [
            {
                'name': 'TechCorp Solutions Ltd.',
                'email': 'info@techcorp.com',
                'phone': '+1-555-0101',
                'tax_code': 'TC001',
                'commercial_registration': 'CR-2021-TC-001',
                'street': '123 Technology Street',
                'building': 'Building A',
                'area': 'Tech District',
                'city': 'New York',
                'post_code': '10001',
                'country': 'United States',
                'website': 'https://www.techcorp.com',
                'terms': 'Payment due within 30 days. Late payments subject to 1.5% monthly service charge.',
            },
            {
                'name': 'Global Manufacturing Inc.',
                'email': 'contact@globalmanuf.com',
                'phone': '+1-555-0202',
                'tax_code': 'GM002',
                'commercial_registration': 'CR-2020-GM-002',
                'street': '456 Industrial Avenue',
                'building': 'Factory Complex B',
                'area': 'Industrial Zone',
                'city': 'Detroit',
                'post_code': '48201',
                'country': 'United States',
                'website': 'https://www.globalmanuf.com',
                'terms': 'Net 45 days. All sales final. Warranty void if tampered.',
            },
            {
                'name': 'Digital Solutions & Services',
                'email': 'hello@digitalsolutions.com',
                'phone': '+44-20-7946-0958',
                'tax_code': 'DS003',
                'commercial_registration': 'CR-2022-DS-003',
                'street': '789 Innovation Lane',
                'building': 'Suite 100',
                'area': 'Business Park',
                'city': 'London',
                'post_code': 'SW1A 1AA',
                'country': 'United Kingdom',
                'website': 'https://www.digitalsolutions.com',
                'terms': 'Payment due upon receipt. Digital services are non-refundable.',
            },
            {
                'name': 'Renewable Energy Partners',
                'email': 'info@renewableep.com',
                'phone': '+49-30-12345678',
                'tax_code': 'RE004',
                'commercial_registration': 'CR-2023-RE-004',
                'street': '321 Green Energy Boulevard',
                'building': 'Eco Building',
                'area': 'Sustainability District',
                'city': 'Berlin',
                'post_code': '10115',
                'country': 'Germany',
                'website': 'https://www.renewableep.com',
                'terms': 'Payment within 60 days. Installation warranty 5 years.',
            },
            {
                'name': 'Healthcare Systems International',
                'email': 'support@healthcaresi.com',
                'phone': '+1-555-0505',
                'tax_code': 'HS005',
                'commercial_registration': 'CR-2021-HS-005',
                'street': '654 Medical Center Drive',
                'building': 'Health Plaza',
                'area': 'Medical District',
                'city': 'Chicago',
                'post_code': '60601',
                'country': 'United States',
                'website': 'https://www.healthcaresi.com',
                'terms': 'Net 30 days. Medical equipment comes with 2-year warranty.',
            },
        ]

        companies = []
        for i in range(min(count, len(companies_data))):
            company = Company.objects.create(**companies_data[i])
            companies.append(company)
            self.stdout.write(f'Created company: {company.name}')

        # Create additional random companies if needed
        if count > len(companies_data):
            additional_names = [
                'Smart Logistics Corp', 'Green Building Solutions', 'Advanced Robotics Ltd',
                'Cloud Services Pro', 'Sustainable Agriculture Co', 'Urban Development Group',
                'Innovation Labs Inc', 'Future Transport Systems', 'Biotech Research Ltd',
                'Digital Marketing Agency'
            ]
            
            for i in range(len(companies_data), count):
                name = random.choice(additional_names) + f' #{i-4}'
                company = Company.objects.create(
                    name=name,
                    email=f'info@{name.lower().replace(" ", "").replace("#", "")}example.com',
                    phone=f'+1-555-{random.randint(1000, 9999)}',
                    tax_code=f'TC{i+1:03d}',
                    city=random.choice(['New York', 'Los Angeles', 'Chicago', 'Houston', 'Phoenix']),
                    country='United States',
                    is_active=random.choice([True, True, True, False])  # Mostly active
                )
                companies.append(company)
                self.stdout.write(f'Created company: {company.name}')

        return companies

    def create_taxes(self):
        """Create sample tax profiles"""
        taxes_data = [
            {'name': 'VAT Standard', 'rate': Decimal('0.20'), 'description': 'Standard VAT rate for most goods and services', 'is_active': True},
            {'name': 'VAT Reduced', 'rate': Decimal('0.05'), 'description': 'Reduced VAT rate for essential items', 'is_active': True},
            {'name': 'Sales Tax', 'rate': Decimal('0.0875'), 'description': 'State sales tax', 'is_active': True},
            {'name': 'Luxury Tax', 'rate': Decimal('0.15'), 'description': 'Additional tax for luxury items', 'is_active': True},
            {'name': 'Export Tax', 'rate': Decimal('0.00'), 'description': 'Zero rate for exports', 'is_active': True},
            {'name': 'Old VAT Rate', 'rate': Decimal('0.18'), 'description': 'Previous VAT rate (no longer active)', 'is_active': False},
        ]

        taxes = []
        for tax_data in taxes_data:
            tax = Tax.objects.create(**tax_data)
            taxes.append(tax)
            self.stdout.write(f'Created tax profile: {tax.name} ({tax.get_percentage()}%)')

        return taxes

    def create_customers(self, count):
        """Create sample customers"""
        first_names = [
            'John', 'Jane', 'Michael', 'Sarah', 'David', 'Emily', 'Robert', 'Lisa',
            'James', 'Maria', 'William', 'Jennifer', 'Richard', 'Linda', 'Charles',
            'Patricia', 'Joseph', 'Elizabeth', 'Thomas', 'Barbara', 'Christopher',
            'Susan', 'Daniel', 'Jessica', 'Matthew', 'Karen', 'Anthony', 'Nancy'
        ]
        
        last_names = [
            'Smith', 'Johnson', 'Williams', 'Brown', 'Jones', 'Garcia', 'Miller',
            'Davis', 'Rodriguez', 'Martinez', 'Hernandez', 'Lopez', 'Gonzalez',
            'Wilson', 'Anderson', 'Thomas', 'Taylor', 'Moore', 'Jackson', 'Martin',
            'Lee', 'Perez', 'Thompson', 'White', 'Harris', 'Sanchez', 'Clark'
        ]

        customers = []
        for i in range(count):
            first_name = random.choice(first_names)
            last_name = random.choice(last_names)
            full_name = f'{first_name} {last_name}'
            
            # Some customers won't have phone numbers
            phone = None
            if random.random() > 0.2:  # 80% chance of having a phone
                phone = f'+1-555-{random.randint(1000, 9999)}'
            
            customer = Coustomer.objects.create(
                name=full_name,
                phone=phone
            )
            customers.append(customer)
            if i % 10 == 0:
                self.stdout.write(f'Created {i+1}/{count} customers...')

        self.stdout.write(f'Created {count} customers')
        return customers

    def create_products(self, count):
        """Create sample products"""
        categories = {
            'Electronics': {
                'manufacturers': ['Apple', 'Samsung', 'Sony', 'LG', 'Dell', 'HP', 'Lenovo', 'Asus'],
                'products': [
                    'Smartphone', 'Laptop', 'Tablet', 'Monitor', 'Keyboard', 'Mouse',
                    'Headphones', 'Speaker', 'Webcam', 'Printer', 'Router', 'TV'
                ]
            },
            'Networking': {
                'manufacturers': ['Cisco', 'Netgear', 'TP-Link', 'Ubiquiti', 'Juniper', 'Aruba'],
                'products': [
                    'Router', 'Switch', 'Access Point', 'Firewall', 'Modem',
                    'Network Cable', 'Patch Panel', 'Antenna'
                ]
            },
            'Office Equipment': {
                'manufacturers': ['Canon', 'Epson', 'Brother', 'Xerox', 'Ricoh', 'Konica'],
                'products': [
                    'Printer', 'Scanner', 'Copier', 'Fax Machine', 'Shredder',
                    'Laminator', 'Projector', 'Whiteboard'
                ]
            },
            'Furniture': {
                'manufacturers': ['Herman Miller', 'Steelcase', 'IKEA', 'Haworth', 'Knoll'],
                'products': [
                    'Office Chair', 'Desk', 'Conference Table', 'Filing Cabinet',
                    'Bookshelf', 'Standing Desk', 'Sofa', 'Cabinet'
                ]
            }
        }

        products = []
        for i in range(count):
            category = random.choice(list(categories.keys()))
            manufacturer = random.choice(categories[category]['manufacturers'])
            product_name = random.choice(categories[category]['products'])
            
            # Generate realistic pricing
            cost_price = Decimal(str(round(random.uniform(50, 2000), 2)))
            # Selling price is cost + margin (20-100%)
            margin_multiplier = random.uniform(1.2, 2.0)
            selling_price = Decimal(str(round(float(cost_price) * margin_multiplier, 2)))
            
            model_number = f'{manufacturer[:2].upper()}-{random.randint(1000, 9999)}'
            
            product = Product.objects.create(
                name=f'{manufacturer} {product_name}',
                description=f'High-quality {product_name.lower()} from {manufacturer}. Perfect for professional use with excellent reliability and performance.',
                product_type=category,
                manfacturer=manufacturer,
                model_number=model_number,
                cost_price=cost_price,
                selling_price=selling_price
            )
            products.append(product)
            if i % 20 == 0:
                self.stdout.write(f'Created {i+1}/{count} products...')

        self.stdout.write(f'Created {count} products')
        return products

    def create_quotes(self, count, companies, customers, products, taxes):
        """Create sample quotes with items"""
        quotes = []
        
        for i in range(count):
            # Random date within the last 6 months
            quote_date = timezone.now() - timedelta(days=random.randint(0, 180))
            
            company = random.choice(companies)
            customer = random.choice(customers)
            tax_profile = random.choice(taxes) if random.random() > 0.1 else None  # 90% have tax
            
            quote = Quote.objects.create(
                company_profile=company,
                customer_profile=customer,
                quote_date=quote_date,
                tax_profile=tax_profile,
                tax_rate=Decimal('0.10') if not tax_profile else Decimal('0.00')
            )
            
            # Add 1-5 items to each quote
            num_items = random.randint(1, 5)
            selected_products = random.sample(products, min(num_items, len(products)))
            
            for product in selected_products:
                quantity = random.randint(1, 10)
                # Sometimes discount the selling price
                if random.random() > 0.7:  # 30% chance of discount
                    unit_price = product.selling_price * Decimal(str(random.uniform(0.8, 0.95)))
                else:
                    unit_price = product.selling_price
                
                total_price = unit_price * quantity
                
                QuoteItem.objects.create(
                    quote=quote,
                    product=product,
                    unit_price=unit_price,
                    quantity=quantity,
                    total_price=total_price
                )
            
            quotes.append(quote)
            if i % 10 == 0:
                self.stdout.write(f'Created {i+1}/{count} quotes...')

        self.stdout.write(f'Created {count} quotes with items')
        return quotes 