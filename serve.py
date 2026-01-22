import click
from flask import Flask, jsonify, request
from machfs import Volume, Folder, File
import os
import book

volume = None

@click.group()
def main():
    """Do nothing"""

def render_directory_listing(volume, currentPath):
    """Generate styled HTML for directory listing."""
    segments = [s for s in currentPath.split('/') if s]

    html = '''<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Browse</title>
<style>
body {
    background-color: #555;
    margin: 0;
    padding: 20px;
}
.container {
    background-color: white;
    max-width: 700px;
    margin: 0 auto;
    padding: 20px 30px;
    font-family: Arial, sans-serif;
}
.nav {
    background-color: #f0f0f0;
    padding: 10px 15px;
    margin: -20px -30px 20px -30px;
    border-bottom: 1px solid #ccc;
}
.breadcrumb {
    font-size: 14px;
}
.breadcrumb a {
    color: #0066cc;
    text-decoration: none;
}
.breadcrumb a:hover {
    text-decoration: underline;
}
.breadcrumb .separator {
    color: #666;
    margin: 0 5px;
}
ul.directory {
    list-style: none;
    padding: 0;
    margin: 0;
}
ul.directory li {
    padding: 10px 0;
    border-bottom: 1px solid #eee;
}
ul.directory li:last-child {
    border-bottom: none;
}
ul.directory a {
    color: #0066cc;
    text-decoration: none;
    font-size: 16px;
}
ul.directory a:hover {
    text-decoration: underline;
}
</style>
</head>
<body>
<div class="container">
<div class="nav">
<div class="breadcrumb">
'''

    # Build breadcrumb
    html += '<a href="/">Root</a>'
    path = ''
    for i, segment in enumerate(segments):
        path += '/' + segment
        html += '<span class="separator">/</span>'
        if i < len(segments) - 1:
            html += f'<a href="{path}">{segment}</a>'
        else:
            html += f'<span>{segment}</span>'

    html += '''
</div>
</div>
<ul class="directory">
'''

    # List directory contents
    for name in sorted(volume.keys()):
        if name.isspace():
            continue
        href = os.path.join(currentPath, name)
        html += f'<li><a href="{href}">{name}</a></li>\n'

    html += '''
</ul>
</div>
</body>
</html>'''
    return html


@click.command()
@click.option('--iso', default='')
def web(iso: str):
    app = Flask(__name__)

    app.config["iso"] = iso

    @app.route('/')
    @app.route('/<path:varargs>')
    def iso_path(varargs=None):
        iso_file = app.config.get('iso')
        with open(iso_file, 'rb') as f:
            flat = f.read()
            volume = Volume()
            volume.read(flat)
            if varargs:
                pathSegments = varargs.split('/')
                bookPath = None
                for index, segment in enumerate(pathSegments):
                    if len(segment) > 0 and not segment.isspace():
                        volume = volume[segment]
                        if hasattr(volume, 'data'):
                            # Found a file (book)
                            bookPath = '/' + '/'.join(pathSegments[:index+1])
                            # End of path is a file, show the index
                            if index + 1 == len(pathSegments):
                                b = book.Book(volume)
                                return b.renderIndex(bookPath)
                            else:
                                # Path extends into file, show the page
                                b = book.Book(volume)
                                result = b.renderPage(int(pathSegments[-1]), bookPath)
                                if result is None:
                                    return "This page contains graphical index data that cannot be rendered.", 404
                                return result

            return render_directory_listing(volume, request.path)

    app.run()


if __name__ == '__main__':
    web()

