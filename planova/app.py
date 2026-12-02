import sys, os
# Add the inner package directory to sys.path so "import planova" resolves to the package
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'planova'))

from planova import create_app

app = create_app()

if __name__ == '__main__':
    # Enable debug mode for development
    app.run(debug=True)
