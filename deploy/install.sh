#!/bin/bash

# Proxy Gateway Installation Script
# Usage: sudo ./install.sh

set -e

INSTALL_DIR="/opt/proxy-gateway"
CONFIG_DIR="/etc/proxy-gateway"
SERVICE_USER="proxy-gateway"

echo "=== Proxy Gateway Installation ==="

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    echo "Please run as root (sudo)"
    exit 1
fi

# Create user if not exists
if ! id "$SERVICE_USER" &>/dev/null; then
    echo "Creating user: $SERVICE_USER"
    useradd -r -s /bin/false $SERVICE_USER
fi

# Create directories
echo "Creating directories..."
mkdir -p $INSTALL_DIR
mkdir -p $CONFIG_DIR
mkdir -p $INSTALL_DIR/config/rules
mkdir -p $INSTALL_DIR/config/subscriptions
mkdir -p /var/log/proxy-gateway
mkdir -p /var/run/proxy-gateway

# Copy files
echo "Copying files..."
cp -r src/ $INSTALL_DIR/
cp pyproject.toml $INSTALL_DIR/
cp config/config.yaml $CONFIG_DIR/

# Install Python dependencies
echo "Installing Python dependencies..."
cd $INSTALL_DIR
pip3 install -e .

# Set permissions
echo "Setting permissions..."
chown -R $SERVICE_USER:$SERVICE_USER $INSTALL_DIR
chown -R $SERVICE_USER:$SERVICE_USER $CONFIG_DIR
chown -R $SERVICE_USER:$SERVICE_USER /var/log/proxy-gateway
chown -R $SERVICE_USER:$SERVICE_USER /var/run/proxy-gateway

# Install systemd service
echo "Installing systemd service..."
cp deploy/proxy-gateway.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable proxy-gateway

echo ""
echo "=== Installation Complete ==="
echo ""
echo "Configuration file: $CONFIG_DIR/config.yaml"
echo "Log directory: /var/log/proxy-gateway"
echo ""
echo "To start the service:"
echo "  sudo systemctl start proxy-gateway"
echo ""
echo "To check status:"
echo "  sudo systemctl status proxy-gateway"
echo ""
echo "To view logs:"
echo "  sudo journalctl -u proxy-gateway -f"
