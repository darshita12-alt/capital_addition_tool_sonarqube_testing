#!/bin/bash
echo "Installing dependencies..."
yum install -y docker
systemctl start docker
systemctl enable docker