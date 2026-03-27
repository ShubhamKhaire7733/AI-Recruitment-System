"""MongoDB URI helper utilities."""
from urllib.parse import quote_plus


def build_mongodb_uri(username, password, cluster, database=None, options=None):
    """
    Build a properly formatted MongoDB URI.
    
    Args:
        username: MongoDB username
        password: MongoDB password (will be URL-encoded)
        cluster: Cluster hostname (e.g., 'smarthire.lggtyrr.mongodb.net')
        database: Database name (optional, can be set in connection string)
        options: Additional connection options as dict (optional)
    
    Returns:
        Formatted MongoDB URI string
    """
    # URL encode the password to handle special characters
    encoded_password = quote_plus(password)
    
    # Build base URI
    uri = f"mongodb+srv://{username}:{encoded_password}@{cluster}"
    
    # Add database if provided
    if database:
        uri += f"/{database}"
    else:
        uri += "/"
    
    # Add options if provided
    if options:
        options_str = "&".join([f"{k}={v}" for k, v in options.items()])
        uri += f"?{options_str}"
    elif not database:
        uri = uri.rstrip('/')
    
    return uri


def validate_mongodb_uri(uri):
    """
    Validate MongoDB URI format and detect common issues.
    
    Returns:
        tuple: (is_valid: bool, error_message: str or None)
    """
    if not uri:
        return False, "MONGODB_URI is empty"
    
    # Check for placeholder values
    if '<' in uri and '>' in uri:
        placeholder = uri[uri.find('<'):uri.find('>')+1]
        return False, f"MONGODB_URI contains placeholder '{placeholder}'. Please replace it with your actual password."
    
    # Check URI format
    if not (uri.startswith('mongodb://') or uri.startswith('mongodb+srv://')):
        return False, "MONGODB_URI must start with 'mongodb://' or 'mongodb+srv://'"
    
    # Check for basic structure
    if '@' not in uri:
        return False, "MONGODB_URI appears to be missing credentials (no '@' found)"
    
    return True, None

