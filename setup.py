import re
from setuptools import setup

version = ''
with open('discord/ext/interaction/__init__.py') as f:
    version = re.search(r'^__version__\s*=\s*[\'"]([^\'"]*)[\'"]', f.read(), re.MULTILINE).group(1)

if not version:
    raise RuntimeError('version is not set')


# requirements.txt is not part of the sdist, so this list must not be read from a file.
install_requires = ['discord.py>=2.7.1,<3']

extras_require = {
    'discordpy': install_requires,
    "http": ["PyNaCl>=1.5"],
    "test": ["pytest", "pytest-cov", "PyNaCl>=1.5"],
    "lint": ["pycodestyle", "black"],
    "docs": ["Sphinx", "sphinxawesome-theme", "sphinx-intl"]
}

setup(
    name='Discord-Extension-Interaction',
    version=version,
    packages=['discord.ext.interaction'],
    url='https://github.com/gunyu1019/discord-extension-interaction',
    license='MIT',
    author='gunyu1019',
    extras_require=extras_require,
    author_email='gunyu1019@yhs.kr',
    description='Application commands, components and modals built on discord.py',
    python_requires='>=3.10',
    long_description=open('README.md', encoding='UTF-8').read(),
    long_description_content_type='text/markdown',
    include_package_data=True,
    install_requires=install_requires,
    classifiers=[
        'Development Status :: 5 - Production/Stable',
        'License :: OSI Approved :: MIT License',
        'Intended Audience :: Developers',
        'Natural Language :: Korean',
        'Natural Language :: English',
        'Programming Language :: Python',
        'Programming Language :: Python :: 3.10',
        'Programming Language :: Python :: 3.11',
        'Programming Language :: Python :: 3.12',
        'Programming Language :: Python :: 3.13',
        'Programming Language :: Python :: 3.14',
        'Topic :: Internet',
        'Topic :: Software Development :: Libraries',
        'Topic :: Software Development :: Libraries :: Python Modules',
        'Topic :: Utilities'
    ]
)