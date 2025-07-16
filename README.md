# 📊 Django Accounting System

A modern, full-featured accounting and quotation management system built with Django, featuring OCR capabilities, dynamic UI interactions, and beautiful PDF generation.

![Django](https://img.shields.io/badge/Django-5.2.3-092E20?style=for-the-badge&logo=django&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.8+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![HTMX](https://img.shields.io/badge/HTMX-1.23.1-3D72D7?style=for-the-badge&logo=htmx&logoColor=white)
![TailwindCSS](https://img.shields.io/badge/Tailwind_CSS-4.0.1-38B2AC?style=for-the-badge&logo=tailwind-css&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)

## ✨ Features

### 🧾 **Quote Management**
- Create and manage professional quotations
- Multi-item quotes with automatic calculations
- Tax profile management with fallback rates
- Company profile integration
- PDF generation with browser-based printing
- Multi-page quote support with pagination

### 📦 **Product Management** 
- Complete product catalog with cost/selling price tracking
- Profit margin calculations at item and quote levels
- Bulk operations and advanced search
- OCR-powered product extraction from documents
- Manufacturer filtering and categorization

### 👥 **Customer & Company Management**
- Customer profile management
- Company profile with logo upload support
- Address management with structured fields
- Active/inactive status tracking

### 🤖 **AI-Powered OCR**
- Extract product information from PDFs and images
- Google GenAI integration with intelligent fallbacks
- Support for multiple file formats (PDF, PNG, JPEG, etc.)
- Structured data extraction with validation

### 🎨 **Modern UI/UX**
- Responsive design with Tailwind CSS
- Dynamic interactions with HTMX (no page reloads)
- Real-time search with 300ms debouncing
- Modal-based forms with instant feedback
- Clean, professional interface

### 📈 **Financial Analytics**
- Profit margin tracking and analysis
- Cost vs selling price validation
- Tax calculation with profile-based rates
- Revenue tracking and dashboard statistics

## 🚀 Quick Start

### Prerequisites
- Python 3.8+
- Node.js (for Tailwind CSS compilation)
- Git

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/aboodmord6/aacounting.git
   cd aacounting
   ```

2. **Create virtual environment**
   ```bash
   python -m venv venv
   # Windows
   venv\Scripts\activate
   # Linux/Mac
   source venv/bin/activate
   ```

3. **Install Python dependencies**
   ```bash
   pip install -r req.txt
   ```

4. **Setup database**
   ```bash
   python manage.py migrate
   python manage.py createsuperuser
   ```

5. **Start Tailwind CSS compiler** (separate terminal)
   ```bash
   python manage.py tailwind start
   ```

6. **Run development server**
   ```bash
   python manage.py runserver
   ```

7. **Access the application**
   - Main app: http://127.0.0.1:8000/
   - Admin panel: http://127.0.0.1:8000/admin/

## 🏗️ Architecture

### Project Structure
```
aacounting/
├── backend/              # Main application logic
│   ├── views/           # Domain-organized views
│   ├── forms/           # Domain-specific forms
│   ├── services/        # Business logic services
│   └── models.py        # Database models
├── theme/               # Tailwind CSS theme
├── templates/           # Django templates
│   ├── pages/          # Main page templates
│   ├── backend/        # CRUD form templates
│   ├── partials/       # HTMX fragments
│   └── pdfTemplates/   # Print layouts
├── static/             # Static assets
└── media/              # User uploads
```

### Key Technologies
- **Backend**: Django 5.2.3 with SQLite
- **Frontend**: HTMX + Tailwind CSS + DaisyUI
- **OCR**: Google GenAI for document processing
- **PDF**: Browser-based printing (no server-side libraries)
- **Images**: Pillow for company logo processing

## 🔧 Configuration

### Environment Variables
Create a `.env` file in the project root:
```bash
SECRET_KEY=your-secret-key-here
DEBUG=True
GOOGLE_API_KEY=your-google-genai-api-key  # Optional for OCR
```

### OCR Setup (Optional)
For OCR functionality, you'll need a Google GenAI API key:
1. Visit [Google AI Studio](https://aistudio.google.com/)
2. Generate an API key
3. Add it to your environment variables or user preferences in the app

## 📚 Usage Examples

### Creating a Quote
1. Navigate to **Quotes** → **Add Quote**
2. Select customer and company profile
3. Add products with quantities and pricing
4. Choose tax profile or set manual rate
5. Generate PDF for printing or sharing

### OCR Product Extraction
1. Go to **Products** → **OCR Extract**
2. Upload a PDF or image document
3. AI will extract product information automatically
4. Review and save extracted products

### Managing Tax Profiles
1. Access **Taxes** section
2. Create reusable tax profiles with rates
3. Apply to quotes for consistent tax calculations

## 🛠️ Development

### Key Patterns
- **Template Constants**: All view files use constants for template paths
- **Domain Organization**: Views and forms split by business domain
- **HTMX Integration**: Dynamic UI with minimal JavaScript
- **Service Layer**: Business logic in dedicated service classes

### Common Commands
```bash
# Database operations
python manage.py makemigrations
python manage.py migrate

# Static files
python manage.py collectstatic

# Create superuser
python manage.py createsuperuser

# Start Tailwind watcher
python manage.py tailwind start
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature-name`
3. Make your changes and test thoroughly
4. Commit with descriptive messages: `git commit -m "Add feature: description"`
5. Push to your fork: `git push origin feature-name`
6. Create a Pull Request

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- Built with ❤️ using Django framework
- UI powered by Tailwind CSS and DaisyUI components
- OCR capabilities provided by Google GenAI
- Dynamic interactions enabled by HTMX

## 📞 Support

If you encounter any issues or have questions:
- Open an issue on GitHub
- Check the documentation in `.github/copilot-instructions.md`
- Review the code structure and patterns

---

**Made with 💻 and ☕ by [aboodmord6](https://github.com/aboodmord6)**
