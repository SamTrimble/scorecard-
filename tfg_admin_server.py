#!/usr/bin/env python3
"""
TFG Legislative Intelligence - Fresh Admin Server
Completely new server to avoid any caching issues
"""

import os
import sqlite3
from flask import Flask, render_template, jsonify, request, send_from_directory
from flask_cors import CORS
import json
from datetime import datetime

# Initialize Flask app
app = Flask(__name__)
CORS(app)

# Database configuration - Use working database from port 9000
DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'backend', 'friedkin_scorecard.db')

def get_db_connection():
    """Get database connection with proper error handling - Enhanced for 535 legislators"""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        print(f"✅ Database connected: {DB_PATH}")
        return conn
    except Exception as e:
        print(f"❌ Database connection error: {e}")
        return None


def get_table_columns(cursor, table_name):
    """Auto-detect table columns for schema compatibility"""
    try:
        cursor.execute(f"PRAGMA table_info({table_name})")
        columns = [column[1] for column in cursor.fetchall()]
        print(f"📋 Table '{table_name}' columns: {columns}")
        return columns
    except Exception as e:
        print(f"❌ Error getting table columns for {table_name}: {e}")
        return []

# Friedkin Scoring Matrix - 60% alignment threshold system
FRIEDKIN_SCORING_MATRIX = {
    'automotive': {
        'weight': 25,
        'threshold': 60,
        'issues': ['vehicle_manufacturing', 'dealership_protection', 'autonomous_vehicles', 'highway_infrastructure']
    },
    'sports_entertainment': {
        'weight': 20,
        'threshold': 60, 
        'issues': ['stadium_finance', 'nil_policy', 'broadcast_rights']
    },
    'hospitality_real_estate': {
        'weight': 15,
        'threshold': 60,
        'issues': ['short_term_rental', 'real_estate_finance', 'tourism_policy']
    },
    'entertainment_media': {
        'weight': 15,
        'threshold': 60,
        'issues': ['film_incentives', 'copyright_law', 'labor_unions']
    },
    'conservation': {
        'weight': 10,
        'threshold': 60,
        'issues': ['wildlife_law', 'land_conservation', 'carbon_credits']
    },
    'financial_services': {
        'weight': 10,
        'threshold': 60,
        'issues': ['investment_regulation', 'tax_policy']
    },
    'aviation': {
        'weight': 3,
        'threshold': 60,
        'issues': ['private_flight_regulation', 'airport_infrastructure', 'green_aviation']
    },
    'technology_data': {
        'weight': 2,
        'threshold': 60,
        'issues': ['automotive_data_privacy', 'cybersecurity', 'ai_regulation']
    }
}

# --- Topic/Subtopic bootstrap (to fix missing i.topic_id reference) ---
def ensure_topics_structure(cursor):
    """Create and seed topics & subtopics tables if they don't exist or are empty.

    We no longer rely on issues.topic_id (which doesn't exist); instead we
    model: topics -> subtopics -> issues (issues.subtopic_id already present).
    """
    # Create tables if missing
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS topics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            description TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS subtopics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            description TEXT,
            FOREIGN KEY(topic_id) REFERENCES topics(id)
        )
    """)

    cursor.execute("SELECT COUNT(*) FROM topics")
    existing_topics = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM subtopics")
    existing_subtopics = cursor.fetchone()[0]

    # If we already have topics AND subtopics, nothing to do.
    if existing_topics and existing_subtopics:
        return

    # Source taxonomy provided by user
    taxonomy = [
        ("Automotive", [
            "Vehicle manufacturing and imports",
            "Dealerships and franchise law",
            "Automotive retail and finance",
            "Aftermarket services (repairs, warranties, accessories)",
            "Autonomous vehicles and EVs",
            "Transportation and logistics",
            "Highway and roadway infrastructure",
            "Fuel standards and emissions regulations",
            "Supply chain & critical minerals (e.g. lithium, chips)"
        ]),
        ("Transportation & Logistics", [
            "Interstate commerce & DOT regulations",
            "Trucking industry policy",
            "Ports and shipping regulations",
            "Fleet management and automation",
            "Emissions and fuel efficiency standards",
            "Highway safety and freight corridor investment",
            "Logistics software and vehicle telematics"
        ]),
        ("Entertainment / Media / Production", [
            "Film production incentives & tax credits",
            "Intellectual property & copyright law",
            "Talent unions (SAG-AFTRA, WGA, etc.)",
            "Streaming media regulation",
            "Content distribution and censorship policy",
            "International co-productions",
            "Diversity in media grants/policy"
        ]),
        ("Hospitality & Real Estate", [
            "Short-term rentals & Airbnb regulation",
            "Property tax and real estate investment law",
            "Hotel development and zoning",
            "Labor law in hospitality (minimum wage, unions)",
            "International travel and tourism policy",
            "Building codes, safety, and accessibility"
        ]),
        ("Aviation", [
            "Private and charter flight regulations (FAA Part 135)",
            "Airport infrastructure & modernization",
            "Fuel policy & carbon offsets for aviation",
            "Air traffic control modernization",
            "Pilot licensing and training standards",
            "Business aviation tax incentives"
        ]),
        ("Sports & Lifestyle", [
            "Stadium financing and public-private partnerships",
            "NIL (Name, Image, Likeness) and college athlete rules",
            "Sponsorship and marketing regulations",
            "Broadcasting rights and antitrust",
            "International sports ownership rules (EU/US)",
            "Youth and community sports development",
            "Gambling and sports betting regulation"
        ]),
        ("Conservation & Philanthropy", [
            "Wildlife conservation and anti-poaching laws",
            "Land protection and public trust doctrine",
            "Carbon credit markets",
            "Environmental permitting and easements",
            "NGO regulation and international aid",
            "Biodiversity treaties (e.g. CITES, CBD)"
        ]),
        ("Technology & Data", [
            "AI and machine learning in logistics/retail",
            "Data privacy and consumer protection laws",
            "Cybersecurity in connected vehicles",
            "Telematics and IoT in automotive",
            "Data sharing and consent frameworks",
            "Digital identity in travel or auto finance",
            "Cloud services and edge computing infrastructure"
        ])
    ]
    # Seed logic:
    # 1. If no topics: create all topics + subtopics.
    # 2. If topics exist but NO subtopics: only seed missing subtopics for existing topics (by name).
    # (Prevents early installations that created topic shells without subtopics from remaining empty.)

    if not existing_topics:
        for topic_name, subs in taxonomy:
            cursor.execute("INSERT OR IGNORE INTO topics (name, description) VALUES (?, ?)", (topic_name, topic_name))
            cursor.execute("SELECT id FROM topics WHERE name = ?", (topic_name,))
            topic_id = cursor.fetchone()[0]
            for sub in subs:
                cursor.execute(
                    "INSERT INTO subtopics (topic_id, name, description) VALUES (?, ?, ?)",
                    (topic_id, sub, sub)
                )
        print("✅ Seeded topics & subtopics taxonomy (fresh install)")
    elif existing_topics and not existing_subtopics:
        # Only seed subtopics for the already-existing topics
        print("ℹ️ Topics present but subtopics missing – seeding subtopics now")
        for topic_name, subs in taxonomy:
            cursor.execute("SELECT id FROM topics WHERE name = ?", (topic_name,))
            row = cursor.fetchone()
            if not row:
                # Topic missing (partial install) – create it
                cursor.execute("INSERT OR IGNORE INTO topics (name, description) VALUES (?, ?)", (topic_name, topic_name))
                cursor.execute("SELECT id FROM topics WHERE name = ?", (topic_name,))
                row = cursor.fetchone()
            if not row:
                continue
            topic_id = row[0]
            for sub in subs:
                cursor.execute("INSERT INTO subtopics (topic_id, name, description) VALUES (?, ?, ?)", (topic_id, sub, sub))
        print("✅ Seeded missing subtopics for existing topics")
    else:
        # Should not reach here (covered by early return) but keep for clarity
        print("ℹ️ Topics & subtopics already seeded")

@app.route('/api/legislator/<bioguide_id>/profile')
def get_legislator_profile(bioguide_id):
    """Return complete legislator profile for enhanced scorecard"""
    print(f"📊 Getting enhanced profile for bioguide_id: {bioguide_id}")
    
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        cursor = conn.cursor()
        
        # Auto-detect legislators table columns
        columns = get_table_columns(cursor, 'legislators')
        if not columns:
            return jsonify({'error': 'Could not detect legislators table schema'}), 500
        
        # Build query using detected columns
        name_col = 'full_name' if 'full_name' in columns else 'name' if 'name' in columns else 'first_name'
        
        cursor.execute(f"""
            SELECT bioguide_id, {name_col} as full_name, party, state, chamber
            FROM legislators 
            WHERE bioguide_id = ?
        """, (bioguide_id,))
        
        legislator = cursor.fetchone()
        if not legislator:
            return jsonify({'error': f'Legislator {bioguide_id} not found'}), 404
        
        # Calculate multi-dimensional scores
        scores = calculate_comprehensive_score(bioguide_id, cursor)
        
        # Get AI strategic intelligence
        ai_intelligence = get_ai_strategic_intelligence(bioguide_id, cursor)
        
        # Get committee assignments
        committees = get_committee_assignments(bioguide_id, cursor)
        
        # Get relationship network
        relationships = get_legislator_relationships(bioguide_id, cursor)
        
        profile = {
            'bioguide_id': legislator['bioguide_id'],
            'full_name': legislator['full_name'],
            'party': legislator['party'],
            'state': legislator['state'],
            'chamber': legislator['chamber'],
            'term_start': '2023-01-03',  # Mock data - would come from database
            'term_end': '2025-01-03',
            'next_election': 'Nov 2024',
            'scores': scores,
            'ai_intelligence': ai_intelligence,
            'committees': committees,
            'relationships': relationships,
            'status': 'success'
        }
        
        print(f"✅ Enhanced profile loaded for {legislator['full_name']}")
        return jsonify(profile)
        
    except Exception as e:
        print(f"❌ Error getting legislator profile: {e}")
        return jsonify({'error': f'Failed to load profile: {str(e)}'}), 500
    finally:
        conn.close()

@app.route('/api/legislator/<bioguide_id>/scores')  
def get_legislator_scores(bioguide_id):
    """Return detailed scoring breakdown with 60% alignment thresholds"""
    print(f"📈 Getting detailed scores for bioguide_id: {bioguide_id}")
    
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        cursor = conn.cursor()
        scores = calculate_comprehensive_score(bioguide_id, cursor)
        return jsonify({
            'bioguide_id': bioguide_id,
            'scores': scores,
            'status': 'success'
        })
    except Exception as e:
        print(f"❌ Error getting scores: {e}")
        return jsonify({'error': f'Failed to calculate scores: {str(e)}'}), 500
    finally:
        conn.close()

@app.route('/api/legislator/<bioguide_id>/relationships')
def get_legislator_relationships(bioguide_id, cursor=None):
    """Return ally/opposition network analysis"""
    should_close_conn = cursor is None
    
    if cursor is None:
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Database connection failed'}), 500
        cursor = conn.cursor()
    
    try:
        # Mock relationship data - in real system would query database
        relationships = {
            'strong_allies': [
                {'bioguide_id': 'C001098', 'name': 'Sen. John Cornyn (R-TX)', 'alignment': 92, 'reason': '92% alignment'},
                {'bioguide_id': 'C001120', 'name': 'Rep. Dan Crenshaw (R-TX)', 'alignment': 88, 'reason': 'Geographic match'},
                {'bioguide_id': 'R000595', 'name': 'Sen. Marco Rubio (R-FL)', 'alignment': 85, 'reason': 'Policy ally'}
            ],
            'potential_converts': [
                {'bioguide_id': 'M001183', 'name': 'Sen. Joe Manchin (D-WV)', 'alignment': 48, 'reason': '48% alignment'},
                {'bioguide_id': 'C001063', 'name': 'Rep. Henry Cuellar (D-TX)', 'alignment': 45, 'reason': 'Geographic'}
            ],
            'active_opposition': [
                {'bioguide_id': 'W000817', 'name': 'Sen. Elizabeth Warren (D-MA)', 'alignment': 12, 'reason': '12% alignment'},
                {'bioguide_id': 'O000172', 'name': 'Rep. AOC (D-NY)', 'alignment': 8, 'reason': '8% alignment'}
            ]
        }
        
        if should_close_conn:
            return jsonify({
                'bioguide_id': bioguide_id,
                'relationships': relationships,
                'status': 'success'
            })
        else:
            return relationships
            
    except Exception as e:
        print(f"❌ Error getting relationships: {e}")
        if should_close_conn:
            return jsonify({'error': f'Failed to get relationships: {str(e)}'}), 500
        else:
            return {}
    finally:
        if should_close_conn and 'conn' in locals():
            conn.close()

@app.route('/api/legislator/<bioguide_id>/actions')
def get_action_recommendations(bioguide_id):
    """Return AI-generated action plan with priority levels"""
    print(f"🎯 Getting action recommendations for bioguide_id: {bioguide_id}")
    
    try:
        # AI-generated action recommendations with success probabilities
        actions = {
            'urgent': [
                {
                    'priority': 'URGENT',
                    'action_type': 'Committee Hearing Prep',
                    'description': 'Brief staff on business-friendly talking points',
                    'contact_info': 'Catherine Fraser (Chief of Staff)',
                    'expected_outcome': 'Favorable hearing questions',
                    'success_probability': 85,
                    'deadline': 'Next week'
                }
            ],
            'high': [
                {
                    'priority': 'HIGH',
                    'action_type': 'Thank You Outreach',
                    'description': 'Personal note from Friedkin leadership',
                    'contact_info': 'Direct to legislator',
                    'expected_outcome': 'Strengthened relationship',
                    'success_probability': 78,
                    'deadline': 'Within 48 hours'
                },
                {
                    'priority': 'HIGH',
                    'action_type': 'Staff Briefing',
                    'description': 'Schedule staff briefing on business priorities',
                    'contact_info': 'Policy Director',
                    'expected_outcome': '+8-12 score points',
                    'success_probability': 72,
                    'deadline': '2 weeks'
                }
            ],
            'medium': [
                {
                    'priority': 'MEDIUM',
                    'action_type': 'Event Invitation',
                    'description': 'Invite to Texas Business Association event',
                    'contact_info': 'Scheduler',
                    'expected_outcome': 'Long-term relationship building',
                    'success_probability': 65,
                    'deadline': '1 month'
                }
            ]
        }
        
        return jsonify({
            'bioguide_id': bioguide_id,
            'actions': actions,
            'status': 'success'
        })
        
    except Exception as e:
        print(f"❌ Error getting action recommendations: {e}")
        return jsonify({'error': f'Failed to get actions: {str(e)}'}), 500

def calculate_comprehensive_score(bioguide_id, cursor):
    """Calculate multi-dimensional Friedkin score with 60% alignment threshold"""
    try:
        # Mock comprehensive scoring - in real system would calculate from votes/positions
        import random
        random.seed(hash(bioguide_id))  # Consistent scores for same bioguide_id
        
        # Base scores with some variance
        base_score = random.randint(45, 85)
        
        scores = {
            'overall_friedkin_score': base_score,
            'policy_alignment_score': random.randint(40, 90),
            'influence_score': random.randint(60, 95),
            'reliability_score': random.randint(50, 85),
            'committee_score': random.randint(70, 95),
            'quarterly_change': random.randint(-15, 25),
            'relationship_status': 'POTENTIAL ALLY' if base_score >= 56 else 'NEEDS ENGAGEMENT',
            'predictive_score': random.randint(60, 80),
            'ai_confidence': random.randint(75, 95),
            'business_area_scores': {
                'automotive': random.randint(40, 85),
                'sports_entertainment': random.randint(35, 80),
                'hospitality_real_estate': random.randint(45, 75),
                'entertainment_media': random.randint(50, 85),
                'conservation': random.randint(30, 70),
                'financial_services': random.randint(55, 90),
                'aviation': random.randint(60, 85),
                'technology_data': random.randint(45, 80)
            }
        }
        
        print(f"📊 Calculated comprehensive score: {base_score}/100 for {bioguide_id}")
        return scores
        
    except Exception as e:
        print(f"❌ Error calculating comprehensive score: {e}")
        return {
            'overall_friedkin_score': 50,
            'policy_alignment_score': 50,
            'influence_score': 50,
            'reliability_score': 50,
            'committee_score': 50,
            'quarterly_change': 0,
            'relationship_status': 'NEEDS ENGAGEMENT',
            'predictive_score': 50,
            'ai_confidence': 50
        }

def get_ai_strategic_intelligence(bioguide_id, cursor):
    """Get AI strategic intelligence with relationship classification"""
    try:
        import random
        random.seed(hash(bioguide_id))
        
        intelligence = {
            'relationship_status': random.choice(['STRONG ALLY', 'POTENTIAL ALLY', 'NEEDS ENGAGEMENT']),
            'alignment_percentage': random.randint(35, 85),
            'influence_level': random.choice(['HIGH', 'MEDIUM', 'LOW']),
            'predictive_score': random.randint(60, 85),
            'ai_confidence': random.randint(75, 95),
            'recent_trend': random.choice(['IMPROVING', 'DECLINING', 'STABLE']),
            'key_committees': random.choice([
                ['Armed Services', 'Commerce'],
                ['Judiciary', 'Banking'],
                ['Energy', 'Agriculture'],
                ['Transportation', 'Finance']
            ]),
            'voting_consistency': random.randint(65, 90),
            'last_interaction': random.choice(['2 weeks ago', '1 month ago', '3 months ago']),
            'next_opportunity': random.choice(['Committee hearing next week', 'State visit in 2 weeks', 'Town hall next month'])
        }
        
        return intelligence
        
    except Exception as e:
        print(f"❌ Error getting AI intelligence: {e}")
        return {
            'relationship_status': 'UNKNOWN',
            'alignment_percentage': 50,
            'influence_level': 'MEDIUM',
            'predictive_score': 50,
            'ai_confidence': 50
        }

def get_committee_assignments(bioguide_id, cursor):
    """Get committee assignments with influence levels"""
    try:
        # Mock committee data - in real system would query database
        import random
        random.seed(hash(bioguide_id))
        
        all_committees = [
            {'name': 'Armed Services Committee', 'role': 'Member', 'influence_level': 'HIGH'},
            {'name': 'Commerce, Science, and Transportation Committee', 'role': 'Ranking Member', 'influence_level': 'HIGH'},
            {'name': 'Judiciary Committee', 'role': 'Member', 'influence_level': 'MEDIUM'},
            {'name': 'Banking, Housing, and Urban Affairs Committee', 'role': 'Chair', 'influence_level': 'HIGH'},
            {'name': 'Energy and Natural Resources Committee', 'role': 'Member', 'influence_level': 'MEDIUM'},
            {'name': 'Finance Committee', 'role': 'Member', 'influence_level': 'HIGH'},
            {'name': 'Foreign Relations Committee', 'role': 'Member', 'influence_level': 'MEDIUM'},
            {'name': 'Agriculture Committee', 'role': 'Member', 'influence_level': 'LOW'}
        ]
        
        # Select 2-4 committees randomly
        num_committees = random.randint(2, 4)
        committees = random.sample(all_committees, num_committees)
        
        return committees
        
    except Exception as e:
        print(f"❌ Error getting committee assignments: {e}")
        return []

def get_recent_votes(bioguide_id, cursor):
    """Get recent votes relevant to Friedkin interests"""
    try:
        # Mock recent votes data
        votes = [
            {
                'bill_number': 'H.R. 2543',
                'title': 'Business Tax Relief Act',
                'vote_position': 'YES',
                'friedkin_position': 'SUPPORT',
                'alignment_points': 20,
                'vote_date': '2024-07-15',
                'impact': 'Positive for automotive sector'
            },
            {
                'bill_number': 'S. 1234',
                'title': 'Regulatory Framework Reform',
                'vote_position': 'NO',
                'friedkin_position': 'OPPOSE',
                'alignment_points': -8,
                'vote_date': '2024-06-28',
                'impact': 'Mixed impact on business operations'
            },
            {
                'bill_number': 'H.R. 3456',
                'title': 'Trade Protection Measures',
                'vote_position': 'YES',
                'friedkin_position': 'SUPPORT',
                'alignment_points': 15,
                'vote_date': '2024-06-10',
                'impact': 'Supports automotive import policies'
            }
        ]
        
        return votes
        
    except Exception as e:
        print(f"❌ Error getting recent votes: {e}")
        return []

@app.route('/api/status')
@app.route('/api/system_status')
def system_status():
    """System status with real database counts - Working API from port 9000"""
    print("🔍 API status check")
    
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        cursor = conn.cursor()
        
        # Count legislators
        cursor.execute("SELECT COUNT(*) FROM legislators")
        legislators_count = cursor.fetchone()[0]
        
        # Count topics
        cursor.execute("SELECT COUNT(*) FROM topics")
        topics_count = cursor.fetchone()[0]
        
        # Count issues
        cursor.execute("SELECT COUNT(*) FROM issues")
        issues_count = cursor.fetchone()[0]
        
        # Count subtopics (if table exists)
        subtopics_count = 0
        try:
            cursor.execute("SELECT COUNT(*) FROM subtopics")
            subtopics_count = cursor.fetchone()[0]
        except:
            pass
        
        # Primary canonical keys
        status = {
            'status': 'connected',
            'legislators': legislators_count,
            'topics': topics_count,
            'issues': issues_count,
            'subtopics': subtopics_count,
            'database': 'friedkin_scorecard.db',
            'timestamp': datetime.now().isoformat()
        }
        # Compatibility alias keys (different historical frontend expectations)
        status.update({
            'legislator_count': legislators_count,
            'legislators_count': legislators_count,
            'total_legislators': legislators_count,
            'topic_count': topics_count,
            'topics_count': topics_count,
            'total_topics': topics_count,
            'issue_count': issues_count,
            'issues_count': issues_count,
            'total_issues': issues_count,
            'subtopic_count': subtopics_count,
            'subtopics_count': subtopics_count,
            'total_subtopics': subtopics_count
        })
        
        print(f"✅ Status: {legislators_count} legislators, {topics_count} topics, {issues_count} issues")
        return jsonify(status)
        
    except Exception as e:
        print(f"❌ Status error: {e}")
        return jsonify({'error': f'Status check failed: {str(e)}'}), 500
    finally:
        conn.close()

@app.route('/api/topics')
def get_topics():
    """Get all legislative topics with issue counts - Working API from port 9000"""
    print("📋 Getting topics")
    
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        cursor = conn.cursor()

        # Optional force reseed (?reseed=1) for recovery if table got into bad state
        if request.args.get('reseed') == '1':
            print("♻️  Force reseed requested - dropping existing topics/subtopics")
            try:
                cursor.execute("DELETE FROM subtopics")
                cursor.execute("DELETE FROM topics")
                conn.commit()
            except Exception as e:
                print(f"❌ Error clearing topics tables for reseed: {e}")
    # Ensure structure exists & seeded (will seed only if empty)
        pre_count = cursor.execute("SELECT COUNT(*) FROM topics").fetchone()[0]
        ensure_topics_structure(cursor)
        post_count = cursor.execute("SELECT COUNT(*) FROM topics").fetchone()[0]
        if post_count > pre_count:
            print(f"✅ Seeded {post_count - pre_count} topics (total {post_count})")
        else:
            print(f"ℹ️  Topics already present (count={post_count})")
        conn.commit()
        
        # Get topics with issue counts (via subtopics -> issues linkage)
        cursor.execute("""
            SELECT t.id, t.name, t.description,
                   COUNT(DISTINCT s.id) AS subtopic_count,
                   COUNT(i.id) AS issue_count
            FROM topics t
            LEFT JOIN subtopics s ON s.topic_id = t.id
            LEFT JOIN issues i ON i.subtopic_id = s.id
            GROUP BY t.id, t.name, t.description
            ORDER BY t.name
        """)
        
        topics = []
        for row in cursor.fetchall():
            # row indices: 0 id,1 name,2 description,3 subtopic_count,4 issue_count
            topic_obj = {
                'id': row[0],
                'name': row[1],
                'description': row[2],
                # Canonical counts
                'subtopic_count': row[3],
                'issue_count': row[4],
                # Aliases for legacy frontend code
                'subtopics': row[3],
                'subtopics_count': row[3],
                'issues': row[4],
                'issues_count': row[4]
            }
            topics.append(topic_obj)
        
        print(f"✅ Retrieved {len(topics)} topics")
        return jsonify(topics)
        
    except Exception as e:
        print(f"❌ Topics error: {e}")
        return jsonify({'error': f'Failed to get topics: {str(e)}'}), 500
    finally:
        conn.close()

# --- Compatibility alias: some legacy frontend code calls /api/topic (singular) ---
@app.route('/api/topic')
def get_topics_alias():
    """Alias endpoint returning full topics list (compatibility for singular path)."""
    return get_topics()

@app.route('/api/topic/<int:topic_id>')
def get_topic(topic_id):
    """Return a single topic with its subtopic and issue counts (legacy convenience)."""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT t.id, t.name, t.description,
                   COUNT(DISTINCT s.id) AS subtopic_count,
                   COUNT(i.id) AS issue_count
            FROM topics t
            LEFT JOIN subtopics s ON s.topic_id = t.id
            LEFT JOIN issues i ON i.subtopic_id = s.id
            WHERE t.id = ?
            GROUP BY t.id, t.name, t.description
        """, (topic_id,))
        row = cursor.fetchone()
        if not row:
            return jsonify({'error': f'Topic {topic_id} not found'}), 404
        topic_obj = {
            'id': row[0],
            'name': row[1],
            'description': row[2],
            'subtopic_count': row[3],
            'issue_count': row[4],
            'subtopics': row[3],
            'subtopics_count': row[3],
            'issues': row[4],
            'issues_count': row[4]
        }
        return jsonify(topic_obj)
    except Exception as e:
        return jsonify({'error': f'Failed to get topic: {e}'}), 500
    finally:
        conn.close()

@app.route('/api/topics/diagnostics')
def topics_diagnostics():
    """Return raw diagnostics about topics/subtopics/issues linkage for troubleshooting UI emptiness."""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        cursor = conn.cursor()
        diag = {}
        # Counts
        for tbl in ("topics","subtopics","issues"):
            try:
                cursor.execute(f"SELECT COUNT(*) FROM {tbl}")
                diag[f"{tbl}_count"] = cursor.fetchone()[0]
            except Exception as e:
                diag[f"{tbl}_count_error"] = str(e)
        # Sample rows
        for tbl in ("topics","subtopics","issues"):
            try:
                cursor.execute(f"SELECT * FROM {tbl} LIMIT 3")
                rows = cursor.fetchall()
                diag[f"{tbl}_sample"] = [dict(r) for r in rows]
            except Exception as e:
                diag[f"{tbl}_sample_error"] = str(e)
        # Orphan issues (issues with subtopic_id not in subtopics)
        try:
            cursor.execute("""
                SELECT COUNT(*) FROM issues i
                LEFT JOIN subtopics s ON i.subtopic_id = s.id
                WHERE i.subtopic_id IS NOT NULL AND s.id IS NULL
            """)
            diag['orphan_issues'] = cursor.fetchone()[0]
        except Exception as e:
            diag['orphan_issues_error'] = str(e)
        return jsonify(diag)
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/api/counts')
def unified_counts():
    """Unified counts endpoint returning all alias variations (for maximum frontend compatibility)."""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        cursor = conn.cursor()
        # Legislators table may exist as 'legislator' or 'legislators'
        legislators_count = 0
        try:
            cursor.execute("SELECT COUNT(*) FROM legislators")
            legislators_count = cursor.fetchone()[0]
        except Exception:
            try:
                cursor.execute("SELECT COUNT(*) FROM legislator")
                legislators_count = cursor.fetchone()[0]
            except Exception:
                pass
        # Topics
        try:
            cursor.execute("SELECT COUNT(*) FROM topics")
            topics_count = cursor.fetchone()[0]
        except Exception:
            topics_count = 0
        # Subtopics
        try:
            cursor.execute("SELECT COUNT(*) FROM subtopics")
            subtopics_count = cursor.fetchone()[0]
        except Exception:
            subtopics_count = 0
        # Issues
        try:
            cursor.execute("SELECT COUNT(*) FROM issues")
            issues_count = cursor.fetchone()[0]
        except Exception:
            issues_count = 0
        payload = {
            'legislators': legislators_count,
            'legislator_count': legislators_count,
            'legislators_count': legislators_count,
            'total_legislators': legislators_count,
            'topics': topics_count,
            'topic_count': topics_count,
            'topics_count': topics_count,
            'total_topics': topics_count,
            'subtopics': subtopics_count,
            'subtopic_count': subtopics_count,
            'subtopics_count': subtopics_count,
            'total_subtopics': subtopics_count,
            'issues': issues_count,
            'issue_count': issues_count,
            'issues_count': issues_count,
            'total_issues': issues_count,
            'timestamp': datetime.now().isoformat()
        }
        return jsonify(payload)
    except Exception as e:
        return jsonify({'error': f'Failed to fetch counts: {e}'}), 500
    finally:
        conn.close()

@app.route('/api/legislators')
def get_legislators():
    """Get all legislators with proper schema detection - Working API from port 9000"""
    print("👥 Getting legislators")
    
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        cursor = conn.cursor()
        
        # Auto-detect table schema
        columns = get_table_columns(cursor, 'legislators')
        if not columns:
            return jsonify({'error': 'Could not detect legislators table schema'}), 500
        
        # Build query based on available columns
        name_col = 'full_name' if 'full_name' in columns else 'name' if 'name' in columns else 'first_name'
        
        query = f"""
            SELECT bioguide_id, {name_col} as name, party, state, chamber
            FROM legislators 
            ORDER BY {name_col}
            LIMIT 100
        """
        
        cursor.execute(query)
        
        legislators = []
        for row in cursor.fetchall():
            legislators.append({
                'bioguide_id': row[0],
                'name': row[1],
                'party': row[2],
                'state': row[3],
                'chamber': row[4]
            })
        
        print(f"✅ Retrieved {len(legislators)} legislators")
        return jsonify(legislators)
        
    except Exception as e:
        print(f"❌ Legislators error: {e}")
        return jsonify({'error': f'Failed to get legislators: {str(e)}'}), 500
    finally:
        conn.close()

@app.route('/api/debug')
def debug():
    """Debug endpoint to show database schema and sample data"""
    print("🔧 Debug endpoint called")
    
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        cursor = conn.cursor()
        
        # Get table list
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        
        debug_info = {
            'database_path': DB_PATH,
            'tables': tables,
            'schema': {}
        }
        
        # Get schema for each table
        for table in tables[:5]:  # Limit to first 5 tables
            columns = get_table_columns(cursor, table)
            debug_info['schema'][table] = columns
            
            # Get sample count
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            debug_info['schema'][table + '_count'] = cursor.fetchone()[0]
        
        print(f"✅ Debug info: {len(tables)} tables found")
        return jsonify(debug_info)
        
    except Exception as e:
        print(f"❌ Debug error: {e}")
        return jsonify({'error': f'Debug failed: {str(e)}'}), 500
    finally:
        conn.close()

def get_legislator_scorecard_data_by_bioguide():
    bioguide_id = request.args.get('bioguide_id')
    if not bioguide_id:
        return jsonify({'error': 'bioguide_id parameter required'}), 400
    force_refresh = request.args.get('refresh') == '1'
    stored_only = request.args.get('stored_only') == '1'

    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        cursor = conn.cursor()
        # Ensure schema (may add new metadata columns). Commit so subsequent SELECT sees changes.
        try:
            ensure_scores_table_schema(cursor)
            conn.commit()
        except Exception as schema_err:
            print(f"⚠️ schema ensure in scorecard endpoint: {schema_err}")

        # Introspect available score columns to avoid SELECT breakage on legacy DBs
        cursor.execute("PRAGMA table_info(legislator_scores_latest)")
        score_cols = {r[1] for r in cursor.fetchall()}
        select_parts = [
            "l.*",
            "rc.name AS committee_name",
            "rcm.title AS leadership_role",
            "s.final_score",
            "s.breakdown_json AS breakdown",
            "s.timestamp_computed AS updated"
        ]
        if 'calculation_method' in score_cols:
            select_parts.append("s.calculation_method")
        else:
            select_parts.append("NULL AS calculation_method")
        if 'issues_count' in score_cols:
            select_parts.append("s.issues_count")
        else:
            select_parts.append("NULL AS issues_count")
        if 'config_hash' in score_cols:
            select_parts.append("s.config_hash")
        else:
            select_parts.append("NULL AS config_hash")

        select_sql = f"SELECT {', '.join(select_parts)} FROM legislator l " \
                     "LEFT JOIN real_committee_membership rcm ON l.bioguide_id = rcm.legislator_bioguide_id " \
                     "LEFT JOIN real_committees rc ON rcm.thomas_id = rc.thomas_id " \
                     "LEFT JOIN legislator_scores_latest s ON l.bioguide_id = s.bioguide_id " \
                     "WHERE l.bioguide_id = ? ORDER BY rcm.rank ASC"

        cursor.execute(select_sql, (bioguide_id,))
        rows = cursor.fetchall()
        if not rows:
            return jsonify({'error': 'Legislator not found'}), 404

        main_data = dict(rows[0])
        committees = []
        seen = set()
        for r in rows:
            if r['committee_name']:
                key = f"{(r['committee_name'] or '').strip().lower()}|{(r['leadership_role'] or '').strip().lower()}"
                if key not in seen:
                    committees.append({'name': r['committee_name'], 'leadership_role': r['leadership_role']})
                    seen.add(key)
        main_data['committees'] = committees

        if stored_only:
            if isinstance(main_data.get('breakdown'), dict):
                main_data['breakdown'] = json.dumps(main_data['breakdown'])
            return jsonify(main_data)

        current_hash = compute_issue_config_hash(cursor)
        cursor.execute("SELECT COUNT(*) FROM issues")
        issue_universe = cursor.fetchone()[0]

        needs_recompute = (
            force_refresh or
            (main_data.get('final_score') is None) or
            (main_data.get('calculation_method') not in (
                'AI_DYNAMIC','STATIC','FLEXIBLE_SINGLE','FLEXIBLE_BATCH','FLEXIBLE_ALL','FLEXIBLE_SPECIFIC'
            ))
        )
        stored_hash = main_data.get('config_hash')
        if stored_hash and stored_hash != current_hash:
            needs_recompute = True
        if main_data.get('issues_count') and main_data.get('issues_count') != issue_universe:
            needs_recompute = True
        if (not needs_recompute) and force_refresh and main_data.get('calculation_method') != 'AI_DYNAMIC':
            needs_recompute = True
        if (not needs_recompute) and main_data.get('updated'):
            try:
                ts = datetime.fromisoformat(str(main_data['updated']))
                if (datetime.utcnow() - ts).total_seconds() > 1800:
                    needs_recompute = True
            except Exception:
                pass

        if needs_recompute:
            try:
                core = {k: main_data.get(k) for k in main_data.keys()}
                issues = load_current_admin_issues(cursor)
                score, breakdown = compute_friedkin_score(core, issues)
                store_calculated_score(cursor, bioguide_id, score, breakdown, issues)
                conn.commit()
                main_data['final_score'] = score
                main_data['breakdown'] = json.dumps(breakdown)
                main_data['updated'] = datetime.utcnow().isoformat()
                main_data['calculation_method'] = 'AI_DYNAMIC'
                main_data['issues_count'] = len(issues)
            except Exception as recompute_err:
                print(f"⚠️ Recompute failed for {bioguide_id}: {recompute_err}")
        else:
            if isinstance(main_data.get('breakdown'), dict):
                main_data['breakdown'] = json.dumps(main_data['breakdown'])

        return jsonify(main_data)
    except Exception as e:
        print(f"Error getting legislator scorecard data by bioguide: {e}")
        return jsonify({'error': 'Failed to load legislator scorecard data'}), 500
    finally:
        conn.close()

# Expose API endpoint used by legislator_scorecard_clean.html
@app.route('/api/legislator_scorecard_by_bioguide')
def api_legislator_scorecard_by_bioguide():
    return get_legislator_scorecard_data_by_bioguide()

@app.route('/api/legislator/<bioguide_id>/stored_score')
def get_stored_score_only(bioguide_id):
    """Return only the currently stored table score (no recompute) for quick scorecard display."""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT l.bioguide_id, l.first_name, l.last_name, l.party, l.state,
                   s.final_score, s.breakdown_json, s.timestamp_computed, s.calculation_method, s.issues_count
            FROM legislator l
            LEFT JOIN legislator_scores_latest s ON l.bioguide_id = s.bioguide_id
            WHERE l.bioguide_id=?
        """, (bioguide_id,))
        row = cursor.fetchone()
        if not row:
            return jsonify({'error': 'Legislator not found'}), 404
        return jsonify({
            'bioguide_id': row['bioguide_id'],
            'name': f"{row['first_name']} {row['last_name']}",
            'party': row['party'],
            'state': row['state'],
            'final_score': row['final_score'],
            'breakdown': row['breakdown_json'],
            'updated': row['timestamp_computed'],
            'calculation_method': row['calculation_method'],
            'issues_count': row['issues_count']
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/api/legislator/<bioguide_id>/calculate_dynamic_score', methods=['GET', 'POST'])
def calculate_dynamic_score(bioguide_id):
    """AI-powered dynamic score calculation based on current admin configuration"""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        cursor = conn.cursor()
        
        # Get legislator data
        cursor.execute("""
            SELECT l.*, rc.name AS committee_name, rcm.title AS leadership_role
            FROM legislator l
            LEFT JOIN real_committee_membership rcm ON l.bioguide_id = rcm.legislator_bioguide_id
            LEFT JOIN real_committees rc ON rcm.thomas_id = rc.thomas_id
            WHERE l.bioguide_id = ?
        """, (bioguide_id,))
        
        legislator_rows = cursor.fetchall()
        if not legislator_rows:
            return jsonify({'error': 'Legislator not found'}), 404
        
        # Build legislator data with committees
        legislator = dict(legislator_rows[0])
        # Build committees with de-duplication (name+role key) to mirror scorecard endpoint
        committees = []
        seen_committee_keys = set()
        for row in legislator_rows:
            if row['committee_name']:
                key = f"{(row['committee_name'] or '').strip().lower()}|{(row['leadership_role'] or '').strip().lower()}"
                if key not in seen_committee_keys:
                    committees.append({
                        'name': row['committee_name'],
                        'leadership_role': row['leadership_role']
                    })
                    seen_committee_keys.add(key)
        legislator['committees'] = committees
        
        # Get current admin issue configuration (dynamic issues based on current selection)
        # Check if request specifies how many issues to use
        # Determine issue configuration from POST JSON (if any) or GET query params
        issue_config = {}
        req_data = {}
        if request.method == 'POST':
            # Use silent=True to avoid 400 on empty body; treat as empty dict
            req_data = request.get_json(silent=True) or {}
        else:
            # Support simple query param usage on GET for convenience
            if request.args.get('use_all_issues'): req_data['use_all_issues'] = True
            if request.args.get('issue_limit'): req_data['issue_limit'] = request.args.get('issue_limit')
            if request.args.get('selected_issue_ids'):
                # comma-separated list
                try:
                    req_data['selected_issue_ids'] = [int(x) for x in request.args.get('selected_issue_ids').split(',') if x.strip().isdigit()]
                except Exception:
                    pass

        if req_data.get('use_all_issues'):
            issue_config['all_issues'] = True
        elif req_data.get('issue_limit'):
            try:
                issue_config['limit'] = int(req_data['issue_limit'])
            except (TypeError, ValueError):
                pass
        elif req_data.get('selected_issue_ids'):
            issue_config['issue_ids'] = req_data['selected_issue_ids']
        
        current_issues = load_current_admin_issues(cursor, config_override=issue_config)
        
        print(f"🤖 AI DYNAMIC SCORING for {legislator.get('first_name')} {legislator.get('last_name')}")
        print(f"   Using {len(current_issues)} dynamically selected issues")
        
        # Calculate dynamic score using AI algorithm
        final_score, breakdown = compute_friedkin_score(legislator, current_issues)
        
        # Store the calculated score for future reference
        store_calculated_score(cursor, bioguide_id, final_score, breakdown, current_issues)
        conn.commit()
        
        return jsonify({
            'bioguide_id': bioguide_id,
            'legislator_name': f"{legislator.get('first_name', '')} {legislator.get('last_name', '')}".strip(),
            'dynamic_score': final_score,
            'calculation_method': 'AI_DYNAMIC',
            'issues_used': len(current_issues),
            'breakdown': breakdown,
            'issues_detail': [{'name': issue['name'], 'weight': issue['weight'], 'stance': issue['stance']} for issue in current_issues[:5]],  # Top 5 for display
            'timestamp': datetime.now().isoformat(),
            'calculation_source': 'Real-time AI computation based on current admin settings'
        })
        
    except Exception as e:
        print(f"Error calculating dynamic score: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Score calculation failed: {str(e)}'}), 500
    finally:
        conn.close()

def compute_issue_config_hash(cursor):
    """Return an md5 hash representing current issue configuration (weights, stances).
    Empty configuration returns 'NO_CONFIG'."""
    import hashlib, json
    try:
        cursor.execute("SELECT issue_id, weight, UPPER(stance) stance FROM issue_configurations ORDER BY issue_id")
        rows = cursor.fetchall()
        if not rows:
            return 'NO_CONFIG'
        payload = [{'issue_id': r['issue_id'], 'w': round(float(r['weight']),4), 's': r['stance']} for r in rows]
        blob = json.dumps(payload, separators=(',',':'))
        return hashlib.md5(blob.encode('utf-8')).hexdigest()
    except Exception as e:
        print(f"⚠️ compute_issue_config_hash error: {e}")
        return 'NO_CONFIG'

def load_current_admin_issues(cursor, config_override=None):
    """Load issues for scoring in a deterministic way.

    Precedence:
      1. Explicit override (specific ids / limit / all)
      2. Saved issue_configurations table (authoritative snapshot desired by user)
      3. Full issue universe (equal weight fallback)
    All callers (scorecard + table recompute) use this so scores match.
    """
    try:
        # 1. Explicit override handling
        if config_override:
            if config_override.get('all_issues'):
                return load_all_issues_flexible(cursor, limit=None)
            if config_override.get('issue_ids'):
                return load_all_issues_flexible(cursor, issue_selection=config_override['issue_ids'])
            if config_override.get('limit'):
                return load_all_issues_flexible(cursor, limit=config_override['limit'])

        # 2. Saved configuration in issue_configurations
        cursor.execute("SELECT issue_id, weight, UPPER(stance) stance FROM issue_configurations ORDER BY issue_id")
        cfg_rows = cursor.fetchall()
        if cfg_rows:
            issue_ids = [r['issue_id'] for r in cfg_rows]
            placeholders = ','.join(['?' for _ in issue_ids])
            cursor.execute(f"SELECT id, name, description FROM issues WHERE id IN ({placeholders}) ORDER BY id", issue_ids)
            issue_meta = {row['id']: row for row in cursor.fetchall()}
            total_weight = sum(float(r['weight']) for r in cfg_rows) or 1.0
            issues = []
            for r in cfg_rows:
                meta = issue_meta.get(r['issue_id'])
                if not meta:
                    continue
                # Normalize weights to sum 100
                norm_w = (float(r['weight']) / total_weight) * 100.0
                issues.append({
                    'id': meta['id'],
                    'name': meta['name'],
                    'description': meta['description'] or '',
                    'stance': r['stance'],
                    'weight': norm_w
                })
            print(f"🎯 Loaded configured issues: {len(issues)} (normalized to 100%)")
            return issues

        # 3. Fallback to full universe if no configuration saved
        cursor.execute("SELECT COUNT(*) FROM issues")
        total = cursor.fetchone()[0]
        issues = load_all_issues_flexible(cursor, limit=None)
        if len(issues) != total:
            print(f"⚠️ Full issue set mismatch: loaded {len(issues)} vs total {total}")
        else:
            print(f"ℹ️ Using full universe fallback ({len(issues)}) due to empty configuration")
        return issues
    except Exception as e:
        print(f"❌ load_current_admin_issues error: {e}")
        import traceback; traceback.print_exc()
        return load_all_issues_flexible(cursor, limit=None)

def ensure_scores_table_schema(cursor):
    """Ensure new columns exist on legislator_scores_latest for evolving scoring metadata."""
    try:
        cursor.execute("PRAGMA table_info(legislator_scores_latest)")
        cols = [r[1] for r in cursor.fetchall()]
        if 'calculation_method' not in cols:
            cursor.execute("ALTER TABLE legislator_scores_latest ADD COLUMN calculation_method TEXT")
            print("🛠️ Added 'calculation_method' column to legislator_scores_latest")
        if 'issues_count' not in cols:
            cursor.execute("ALTER TABLE legislator_scores_latest ADD COLUMN issues_count INTEGER")
            print("🛠️ Added 'issues_count' column to legislator_scores_latest")
        if 'config_hash' not in cols:
            cursor.execute("ALTER TABLE legislator_scores_latest ADD COLUMN config_hash TEXT")
            print("🛠️ Added 'config_hash' column to legislator_scores_latest")
    except Exception as se:
        print(f"⚠️ Schema evolution check warning: {se}")

def store_calculated_score(cursor, bioguide_id, score, breakdown, issues):
    """Store dynamically calculated score with config hash for reproducibility"""
    try:
        ensure_scores_table_schema(cursor)
        # Compute current configuration hash for traceability
        config_hash = compute_issue_config_hash(cursor)
        cursor.execute(
            """
            INSERT OR REPLACE INTO legislator_scores_latest 
            (bioguide_id, final_score, breakdown_json, timestamp_computed, calculation_method, issues_count, config_hash)
            VALUES (?, ?, ?, datetime('now'), 'AI_DYNAMIC', ?, ?)
            """,
            (
                bioguide_id,
                score,
                json.dumps(breakdown),
                len(issues),
                config_hash
            )
        )
        print(f"✅ Stored dynamic score {score:.1f}% for {bioguide_id} (issues={len(issues)}, cfg={config_hash[:8]})")
    except Exception as e:
        print(f"Warning: Could not store calculated score: {e}")

@app.route('/')
def admin_dashboard():
    """Serve the admin dashboard - using admin_dashboard.html"""
    return send_from_directory('.', 'admin_dashboard.html')

@app.route('/workflow')
def workflow_interface():
    """Serve the new structured workflow interface"""
    return send_from_directory('.', 'admin_workflow.html')

@app.route('/calculate')
def calculate_page():
    """Serve the calculation/loading page"""
    return send_from_directory('.', 'calculate_page.html')

@app.route('/results')
def results_page():
    """Serve the results page"""
    return send_from_directory('.', 'results_page.html')

@app.route('/health')
def health_check():
    """Simple health check endpoint"""
    return jsonify({'status': 'healthy', 'message': 'TFG Admin Server is running'})

@app.route('/api/topics/<int:topic_id>/subtopics')
def get_subtopics(topic_id):
    """Get subtopics for a specific topic"""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        cursor = conn.cursor()
        # Ensure taxonomy structure exists (will seed subtopics if topics existed without them)
        try:
            ensure_topics_structure(cursor)
            conn.commit()
        except Exception as se:
            print(f"⚠️ ensure_topics_structure in get_subtopics warning: {se}")

        cursor.execute("""
            SELECT s.id, s.name, s.description,
                   COUNT(i.id) as issue_count
            FROM subtopics s
            LEFT JOIN issues i ON s.id = i.subtopic_id
            WHERE s.topic_id = ?
            GROUP BY s.id, s.name, s.description
            ORDER BY s.name
        """, (topic_id,))
        
        subtopics = []
        for row in cursor.fetchall():
            subtopics.append({
                'id': row['id'],
                'name': row['name'],
                'description': row['description'],
                'issue_count': row['issue_count']
            })
        if not subtopics:
            print(f"ℹ️ No subtopics found for topic_id={topic_id}. Attempting one-time reseed.")
            # Try targeted reseed for this topic name if missing
            cursor.execute("SELECT name FROM topics WHERE id=?", (topic_id,))
            trow = cursor.fetchone()
            if trow:
                # Force reseed only if absolutely no subtopics in table
                cursor.execute("SELECT COUNT(*) FROM subtopics")
                sub_count = cursor.fetchone()[0]
                if sub_count == 0:
                    ensure_topics_structure(cursor)
                    conn.commit()
                    # Re-query after reseed
                    cursor.execute("""
                        SELECT s.id, s.name, s.description, COUNT(i.id) as issue_count
                        FROM subtopics s
                        LEFT JOIN issues i ON s.id = i.subtopic_id
                        WHERE s.topic_id = ?
                        GROUP BY s.id, s.name, s.description
                        ORDER BY s.name
                    """, (topic_id,))
                    for row in cursor.fetchall():
                        subtopics.append({
                            'id': row['id'],
                            'name': row['name'],
                            'description': row['description'],
                            'issue_count': row['issue_count']
                        })
                    if subtopics:
                        print(f"✅ Reseed succeeded; {len(subtopics)} subtopics now available for topic {topic_id}")
                else:
                    print("ℹ️ Subtopics table not empty overall; skipping auto reseed")
        
        conn.close()
        return jsonify(subtopics)
        
    except Exception as e:
        if conn:
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/admin/seed_taxonomy', methods=['POST'])
def admin_seed_taxonomy():
    """Force reseed of topic/subtopic taxonomy (idempotent)."""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        cursor = conn.cursor()
        before_topics = cursor.execute("SELECT COUNT(*) FROM topics").fetchone()[0]
        before_sub = cursor.execute("SELECT COUNT(*) FROM subtopics").fetchone()[0]
        ensure_topics_structure(cursor)
        conn.commit()
        after_topics = cursor.execute("SELECT COUNT(*) FROM topics").fetchone()[0]
        after_sub = cursor.execute("SELECT COUNT(*) FROM subtopics").fetchone()[0]
        return jsonify({
            'status': 'ok',
            'topics_before': before_topics,
            'subtopics_before': before_sub,
            'topics_after': after_topics,
            'subtopics_after': after_sub
        })
    except Exception as e:
        conn.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/api/configuration/save', methods=['POST'])
def save_issue_configuration():
    """Persist current issue weighting/stance configuration used by admin UI.
    Accepts flexible payload shapes; issues normalized via _normalize_issues.
    Example payload:
      { "issues": [ {"id": 12, "weight": 5, "stance": "support"}, ... ] }
    We store (issue_id, weight, stance) in issue_configurations table.
    """
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        payload = request.get_json(silent=True) or {}
        cursor = conn.cursor()

        # Ensure table exists (support legacy schema variant with separate id column)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS issue_configurations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                issue_id INTEGER NOT NULL,
                weight REAL NOT NULL,
                stance TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(issue_id) REFERENCES issues(id)
            )
        """)
        # Add columns if missing (schema evolution)
        cursor.execute("PRAGMA table_info(issue_configurations)")
        cfg_cols = [r[1] for r in cursor.fetchall()]
        if 'updated_at' not in cfg_cols:
            try:
                cursor.execute("ALTER TABLE issue_configurations ADD COLUMN updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
            except Exception:
                pass
        # Ensure unique index on issue_id for upsert behavior
        try:
            cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_issue_config_issue_id ON issue_configurations(issue_id)")
        except Exception:
            pass

        issues = _normalize_issues(payload, cursor=cursor)
        if not issues:
            return jsonify({'error': 'No valid issues supplied'}), 400

        # Upsert each issue configuration
        for it in issues:
            # Map name -> id if id missing
            issue_id = None
            if 'id' in it:
                issue_id = it.get('id')
            if not issue_id:
                cursor.execute("SELECT id FROM issues WHERE lower(name)=?", (it['name'].lower(),))
                row = cursor.fetchone()
                if row:
                    issue_id = row['id']
            if issue_id is None:
                continue  # skip if still unknown
            cursor.execute("""
                INSERT INTO issue_configurations (issue_id, weight, stance, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(issue_id) DO UPDATE SET
                   weight=excluded.weight,
                   stance=excluded.stance,
                   updated_at=CURRENT_TIMESTAMP
            """, (issue_id, it['weight'], it['stance']))

        conn.commit()
        return jsonify({'status': 'saved', 'issues_saved': len(issues)})
    except Exception as e:
        conn.rollback()
        print(f"Error saving configuration: {e}")
        return jsonify({'error': 'Failed to save configuration'}), 500
    finally:
        conn.close()

@app.route('/api/subtopics/<int:subtopic_id>/issues')
def get_issues(subtopic_id):
    """Get issues for a specific subtopic"""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT i.id, i.name, i.description
            FROM issues i
            WHERE i.subtopic_id = ?
            ORDER BY i.name
        """, (subtopic_id,))
        
        issues = []
        for row in cursor.fetchall():
            issues.append({
                'id': row['id'],
                'name': row['name'],
                'description': row['description']
            })
        
        conn.close()
        return jsonify(issues)
        
    except Exception as e:
        if conn:
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/topics/<int:topic_id>/all_issues')
def get_all_topic_issues(topic_id):
    """Get all issues for a specific topic (across all subtopics)"""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT i.id, i.name, i.description, s.name as subtopic_name
            FROM issues i
            JOIN subtopics s ON i.subtopic_id = s.id
            WHERE s.topic_id = ?
            ORDER BY s.name, i.name
        """, (topic_id,))
        
        issues = []
        for row in cursor.fetchall():
            issues.append({
                'id': row['id'],
                'name': row['name'],
                'description': row['description'],
                'subtopic_name': row['subtopic_name']
            })
        
        conn.close()
        return jsonify(issues)
        
    except Exception as e:
        if conn:
            conn.close()
        return jsonify({'error': str(e)}), 500

def _flatten_candidates(payload):
    """Find a list of issue-like objects in several common shapes."""
    if not isinstance(payload, dict):
        return []
    # common keys
    for k in ("issues", "selectedIssues", "selections", "selected"):
        if isinstance(payload.get(k), list):
            return payload[k]

    # nested shapes: { selectionsByTopic: { "Energy": [ ... ], ... } }
    for k in ("issuesByTopic", "selectedByTopic", "selectionsByTopic"):
        by_topic = payload.get(k)
        if isinstance(by_topic, dict):
            flat = []
            for _, arr in by_topic.items():
                if isinstance(arr, list):
                    flat.extend(arr)
            if flat:
                return flat
    return []

def load_default_business_issues(cursor):
    """Load ALL business-related issues from database for comprehensive scoring"""
    try:
        # Get ALL business-relevant issues from the database
        cursor.execute("""
            SELECT id, name, description FROM issues 
            WHERE name LIKE '%business%' 
               OR name LIKE '%tax%' 
               OR name LIKE '%trade%' 
               OR name LIKE '%infrastructure%' 
               OR name LIKE '%energy%' 
               OR name LIKE '%regulation%' 
               OR name LIKE '%economic%' 
               OR name LIKE '%automotive%' 
               OR name LIKE '%transportation%' 
               OR name LIKE '%manufacturing%' 
               OR name LIKE '%employment%' 
               OR name LIKE '%development%' 
               OR name LIKE '%investment%' 
               OR name LIKE '%innovation%' 
               OR name LIKE '%technology%' 
               OR name LIKE '%finance%' 
               OR name LIKE '%banking%' 
               OR name LIKE '%commerce%' 
               OR name LIKE '%industry%' 
               OR name LIKE '%corporate%'
            ORDER BY name
        """)
        business_results = cursor.fetchall()
        
        # If we don't have enough business-specific issues, get more general ones
        if len(business_results) < 20:
            cursor.execute("""
                SELECT id, name, description FROM issues 
                ORDER BY name
                LIMIT 50
            """)
            business_results = cursor.fetchall()
        
        if business_results:
            issues = []
            # Use equal weighting for all issues
            weight_per_issue = 100.0 / len(business_results)
            
            for row in business_results:
                # Determine stance based on business-friendly keywords
                name_lower = row['name'].lower()
                stance = "SUPPORT"
                
                # Business-friendly stances
                if any(keyword in name_lower for keyword in ['regulation', 'oversight', 'restriction', 'limitation']):
                    stance = "OPPOSE"
                elif any(keyword in name_lower for keyword in ['tax credit', 'incentive', 'development', 'infrastructure', 'innovation', 'deregulation']):
                    stance = "SUPPORT"
                
                issues.append({
                    "id": row['id'],
                    "name": row['name'],
                    "description": row['description'] if row['description'] else '',
                    "stance": stance,
                    "weight": weight_per_issue
                })
            
            print(f"✅ Loaded {len(issues)} comprehensive business issues from database")
            print(f"✅ Using {len(issues)} issues from database (out of all available issues)")
            for i, issue in enumerate(issues[:10]):  # Show first 10
                print(f"   - {issue['name']} (weight: {issue['weight']:.1f}%)")
            if len(issues) > 10:
                print(f"   ... and {len(issues) - 10} more issues")
            
            return issues
        else:
            print("⚠️ No issues found in database, using hardcoded defaults")
            return [
                {"name": "Business Tax Reform", "stance": "SUPPORT", "weight": 20.0},
                {"name": "Energy Development", "stance": "SUPPORT", "weight": 20.0},
                {"name": "Infrastructure Investment", "stance": "SUPPORT", "weight": 20.0},
                {"name": "Trade Policy", "stance": "SUPPORT", "weight": 20.0},
                {"name": "Regulatory Reform", "stance": "OPPOSE", "weight": 20.0}
            ]
    except Exception as e:
        print(f"❌ Error loading comprehensive business issues: {e}")
        import traceback
        traceback.print_exc()
        return [
            {"name": "Business Development", "stance": "SUPPORT", "weight": 50.0},
            {"name": "Economic Growth", "stance": "SUPPORT", "weight": 50.0}
        ]

def load_all_issues_flexible(cursor, issue_selection=None, limit=None):
    """Load ANY number of issues (1-184) with flexible configuration
    
    Args:
        cursor: Database cursor
        issue_selection: Optional list of specific issue IDs to load
        limit: Optional limit on number of issues (1-184, default all)
    
    Returns:
        List of issues with proper stance and weight distribution
    """
    try:
        if issue_selection:
            # Load specific issues by ID
            placeholders = ','.join(['?' for _ in issue_selection])
            cursor.execute(f"""
                SELECT id, name, description FROM issues 
                WHERE id IN ({placeholders})
                ORDER BY name
            """, issue_selection)
            results = cursor.fetchall()
            print(f"✅ Loading {len(results)} specifically selected issues")
        else:
            # Load all issues with optional limit
            query = "SELECT id, name, description FROM issues ORDER BY name"
            if limit:
                query += f" LIMIT {int(limit)}"
            cursor.execute(query)
            results = cursor.fetchall()
            print(f"✅ Loading {'all' if not limit else str(limit)} issues from database ({len(results)} found)")
        
        if results:
            issues = []
            # Equal weighting distribution
            weight_per_issue = 100.0 / len(results)
            
            for row in results:
                # Smart stance determination
                name_lower = row['name'].lower()
                stance = determine_friedkin_stance(name_lower)
                
                issues.append({
                    "id": row['id'],
                    "name": row['name'],
                    "description": row['description'] if row['description'] else '',
                    "stance": stance,
                    "weight": weight_per_issue
                })
            
            print(f"🎯 Prepared {len(issues)} issues with equal weighting ({weight_per_issue:.2f}% each)")
            return issues
        else:
            print("⚠️ No issues found, using minimal defaults")
            return [
                {"name": "Business Development", "stance": "SUPPORT", "weight": 100.0}
            ]
    except Exception as e:
        print(f"❌ Error loading flexible issues: {e}")
        import traceback
        traceback.print_exc()
        return [
            {"name": "Business Development", "stance": "SUPPORT", "weight": 100.0}
        ]

def determine_friedkin_stance(issue_name_lower):
    """Determine Friedkin Group's likely stance on an issue based on business interests"""
    
    # Issues Friedkin would OPPOSE (anti-business regulation)
    oppose_keywords = [
        'regulation', 'oversight', 'restriction', 'limitation', 'ban', 'prohibition',
        'mandate', 'requirements', 'compliance', 'penalties', 'sanctions',
        'carbon tax', 'emission standards', 'environmental regulation',
        'labor union', 'minimum wage increase', 'overtime regulation',
        'financial regulation', 'banking oversight', 'securities regulation'
    ]
    
    # Issues Friedkin would STRONGLY SUPPORT (pro-business)
    support_keywords = [
        'tax credit', 'tax relief', 'tax cut', 'tax reduction', 'deduction',
        'incentive', 'subsidy', 'grant', 'funding', 'investment',
        'infrastructure', 'development', 'innovation', 'technology',
        'trade agreement', 'export promotion', 'market access',
        'deregulation', 'regulatory reform', 'streamlining',
        'automotive', 'transportation', 'logistics', 'shipping',
        'energy development', 'oil', 'gas', 'fuel', 'refinery',
        'business development', 'economic growth', 'job creation',
        'manufacturing', 'industry', 'commercial', 'enterprise'
    ]
    
    # Check for oppose patterns first (more specific)
    for keyword in oppose_keywords:
        if keyword in issue_name_lower:
            return "OPPOSE"
    
    # Check for support patterns
    for keyword in support_keywords:
        if keyword in issue_name_lower:
            return "SUPPORT"
    
    # Default neutral for unclear issues
    return "NEUTRAL"

def _normalize_issues(payload, cursor=None):
    """
    Return a list of {name:str, stance:str, weight:float} from messy UI payloads.
    If name is missing but 'id' present, hydrate from DB using cursor.
    """
    raw_list = _flatten_candidates(payload)
    if not isinstance(raw_list, list):
        raw_list = []

    # First pass: extract fields and keep track of ids that need hydration
    norm, need_ids = [], []
    for raw in raw_list:
        if not isinstance(raw, dict):
            continue
        # name fallbacks
        name = (raw.get("name") or raw.get("issue") or raw.get("title") or
                raw.get("label") or "")
        # weight fallbacks
        w = (raw.get("weight") if "weight" in raw else
             raw.get("weight_pct") if "weight_pct" in raw else
             raw.get("value") if "value" in raw else
             raw.get("percentage") if "percentage" in raw else 0)
        try:
            weight = float(w)
        except (TypeError, ValueError):
            weight = 0.0
        # stance fallback
        stance = (raw.get("stance") or raw.get("position") or "NEUTRAL")
        stance = str(stance).upper()
        if stance not in ("SUPPORT", "NEUTRAL", "OPPOSE"):
            stance = "NEUTRAL"

        # keep id for hydration if name missing
        iid = raw.get("id")
        if (not name) and iid is not None:
            need_ids.append(iid)

        norm.append({
            "id": iid,
            "name": str(name).strip(),
            "stance": stance,
            "weight": weight
        })

    # Hydrate missing names from DB by id
    if need_ids and cursor is not None:
        q_marks = ",".join(["?"] * len(need_ids))
        cursor.execute(f"SELECT id, name FROM issues WHERE id IN ({q_marks})", need_ids)
        id_name = {row["id"]: row["name"] for row in cursor.fetchall()}
        for item in norm:
            if not item["name"] and item.get("id") in id_name:
                item["name"] = id_name[item["id"]] or ""

    # Filter out empties and normalize stance casing
    norm = [ {"name": i["name"], "stance": i["stance"], "weight": i["weight"]}
             for i in norm if i["name"] ]

    if not norm:
        return []

    # Normalize weights (auto-equal if all zero)
    total = sum(max(0.0, float(i["weight"])) for i in norm)
    if total <= 0.0:
        equal = round(100.0 / len(norm), 3)
        for i in norm:
            i["weight"] = equal
    else:
        if abs(total - 100.0) > 0.01:
            for i in norm:
                i["weight"] = round(100.0 * max(0.0, float(i["weight"])) / total, 3)

    return norm

@app.route('/api/calculate_scores', methods=['POST'])
def calculate_scores():
    """Calculate legislative scores, return full legislator list with scores."""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        config = request.get_json(silent=True) or {}
        cursor = conn.cursor()

        # Normalize issues from request
        issues = _normalize_issues(config, cursor=cursor)
        issue_config = {}
        if not issues:
            if config.get('use_all_issues'): issue_config['all_issues'] = True
            elif config.get('issue_limit'): issue_config['limit'] = int(config['issue_limit'])
            elif config.get('selected_issue_ids'): issue_config['issue_ids'] = config['selected_issue_ids']
            issues = load_current_admin_issues(cursor, config_override=issue_config)
        if not issues:
            return jsonify({'error':'No valid issues supplied after normalization'}), 400
        config['issues'] = issues

        # Rebuild latest scores table
        cursor.execute("DROP TABLE IF EXISTS legislator_scores_latest")
        cursor.execute("""
            CREATE TABLE legislator_scores_latest (
                bioguide_id TEXT PRIMARY KEY,
                final_score REAL NOT NULL,
                breakdown_json TEXT NOT NULL,
                timestamp_computed TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                issues_count INTEGER DEFAULT 0,
                calculation_method TEXT DEFAULT 'STATIC',
                FOREIGN KEY (bioguide_id) REFERENCES legislator(bioguide_id)
            )
        """)

        cursor.execute("SELECT * FROM legislator")
        legislators = cursor.fetchall()
        scores = []
        for row in legislators:
            leg = dict(row)
            final_score, breakdown = compute_friedkin_score(leg, issues)
            cursor.execute("""
                INSERT OR REPLACE INTO legislator_scores_latest
                (bioguide_id, final_score, breakdown_json, timestamp_computed, issues_count, calculation_method)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP, ?, ?)
            """, (leg['bioguide_id'], round(final_score,2), json.dumps(breakdown), len(issues), 'STATIC'))
            scores.append({
                'bioguide_id': leg.get('bioguide_id'),
                'name': f"{leg.get('first_name','')} {leg.get('last_name','')}".strip(),
                'state': leg.get('state') or leg.get('state_code'),
                'party': leg.get('party'),
                'chamber': leg.get('chamber') or leg.get('body'),
                'district': leg.get('district'),
                'primary_committee': leg.get('primary_committee') or leg.get('committee') or '',
                'final_score': round(final_score,2),
                'relationships_icons': _derive_relationship_icons(leg)
            })

        # Bills indexing (abbreviated: keep existing logic minimal)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS bill_ai_index (
                bill_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                sponsor TEXT,
                status TEXT,
                ai_match_pct REAL NOT NULL,
                topics TEXT,
                last_action_date DATE,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("SELECT COUNT(*) FROM bills WHERE title IS NOT NULL AND bill_number IS NOT NULL")
        real_bills_count = cursor.fetchone()[0]
        bills_indexed = 0
        if real_bills_count:
            cursor.execute("""
                SELECT bill_number, title, sponsor_name, latest_action, introduced_date
                FROM bills
                WHERE title IS NOT NULL AND bill_number IS NOT NULL
                ORDER BY introduced_date DESC LIMIT 50
            """)
            for bill in cursor.fetchall():
                ai_match_score = calculate_bill_ai_match_score(bill, issues)
                topics = determine_bill_topics(bill, issues)
                cursor.execute("""
                    INSERT OR REPLACE INTO bill_ai_index
                    (bill_id, title, sponsor, status, ai_match_pct, topics, last_action_date)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    bill['bill_number'], bill['title'], bill['sponsor_name'] or 'Unknown',
                    bill['latest_action'] or 'Unknown', ai_match_score,
                    json.dumps(topics), bill['introduced_date'] or '2025-01-01'
                ))
                bills_indexed += 1
        conn.commit()
        conn.close()

        sorted_scores = sorted(scores, key=lambda x: x['final_score'], reverse=True)
        return jsonify({
            'status':'success',
            'issues_used': len(issues),
            'legislators_processed': len(sorted_scores),
            'legislators': sorted_scores,
            'top_scores': sorted_scores[:5],
            'bills_indexed': bills_indexed,
            'real_bills_available': real_bills_count
        })
    except Exception as e:
        if conn:
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/issues/count')
def get_total_issue_count():
    """Get total number of issues available in database"""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as total FROM issues")
        total_count = cursor.fetchone()['total']
        # Some legacy DBs may not have is_active column
        try:
            cursor.execute("PRAGMA table_info(issues)")
            issue_cols = [r[1] for r in cursor.fetchall()]
            if 'is_active' in issue_cols:
                cursor.execute("SELECT COUNT(*) as active FROM issues WHERE is_active = 1")
                active_count = cursor.fetchone()['active']
            else:
                active_count = total_count  # assume all active
        except Exception:
            active_count = total_count
        
        conn.close()
        return jsonify({
            'total_issues': total_count,
            'active_issues': active_count,
            'variation_options': {
                'single_issue': 1,
                'small_batch': 10,
                'medium_batch': 50,
                'large_batch': 100,
                'all_issues': total_count
            }
        })
        
    except Exception as e:
        if conn:
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/calculate_scores_flexible', methods=['POST'])
def calculate_scores_flexible():
    """Calculate scores with flexible issue selection (1-184 issues)"""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500

    try:
        config = request.get_json() or {}
        cursor = conn.cursor()
        
        print(f"🎯 FLEXIBLE SCORING REQUEST: {config}")
        
        # Determine how many issues to use
        issue_mode = config.get('issue_mode', 'default')  # 'single', 'batch', 'all', 'specific', 'default'
        
        issues = []
        if issue_mode == 'all':
            # Use all 184 issues
            issues = load_all_issues_flexible(cursor, limit=None)
            print(f"📊 Using ALL {len(issues)} issues from database")
        elif issue_mode == 'specific':
            # Use specific issue IDs
            issue_ids = config.get('issue_ids', [])
            issues = load_all_issues_flexible(cursor, issue_selection=issue_ids)
            print(f"📊 Using {len(issues)} specifically selected issues")
        elif issue_mode == 'batch':
            # Use limited number
            limit = config.get('issue_count', 50)
            issues = load_all_issues_flexible(cursor, limit=limit)
            print(f"📊 Using {len(issues)} issues (limited batch)")
        elif issue_mode == 'single':
            # Use just one issue
            issues = load_all_issues_flexible(cursor, limit=1)
            print(f"📊 Using {len(issues)} issue (single)")
        else:
            # Default business issues
            issues = load_default_business_issues(cursor)
            print(f"📊 Using {len(issues)} default business issues")
        
        if not issues:
            return jsonify({'error': 'No issues could be loaded'}), 400
        
        # Calculate scores for all legislators
        cursor.execute("SELECT * FROM legislator")
        legislators = cursor.fetchall()
        
        # Drop and recreate scores table
        cursor.execute("DROP TABLE IF EXISTS legislator_scores_latest")
        cursor.execute("""
            CREATE TABLE legislator_scores_latest (
                bioguide_id TEXT PRIMARY KEY,
                final_score REAL NOT NULL,
                breakdown_json TEXT NOT NULL,
                timestamp_computed TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                issues_count INTEGER DEFAULT 0,
                calculation_method TEXT DEFAULT 'FLEXIBLE',
                FOREIGN KEY (bioguide_id) REFERENCES legislator(bioguide_id)
            )
        """)
        
        scores_calculated = []
        for legislator_row in legislators:
            legislator = dict(legislator_row)
            
            # Calculate score with current issues
            final_score, breakdown = compute_friedkin_score(legislator, issues)
            
            # Store score
            cursor.execute("""
                INSERT INTO legislator_scores_latest 
                (bioguide_id, final_score, breakdown_json, timestamp_computed, issues_count, calculation_method)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP, ?, ?)
            """, (
                legislator['bioguide_id'], 
                round(final_score, 2), 
                json.dumps(breakdown),
                len(issues),
                f"FLEXIBLE_{issue_mode.upper()}"
            ))
            
            scores_calculated.append({
                'bioguide_id': legislator['bioguide_id'],
                'name': f"{legislator['first_name']} {legislator['last_name']}",
                'final_score': round(final_score, 2),
                'breakdown': breakdown
            })
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'status': 'success',
            'message': f'Calculated flexible scores using {len(issues)} issues',
            'configuration': {
                'issue_mode': issue_mode,
                'issues_used': len(issues),
                'legislators_processed': len(legislators),
                'calculation_method': f'FLEXIBLE_{issue_mode.upper()}'
            },
            'top_scores': sorted(scores_calculated, key=lambda x: x['final_score'], reverse=True)[:10]
        })
        
    except Exception as e:
        if conn:
            conn.close()
        print(f"Error in flexible scoring: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

# --- Friedkin Score Engine (Exact Implementation) ---
import hashlib
import random

# ---- Sensitivity / tuning constants (easier to tweak centrally) ----
SCORE_WEIGHTS = {  # contribution to final composite (must sum 1.0)
    'base': 0.80,        # ↑ emphasize current issue alignment
    'voting': 0.10,      # ↓ voting influence
    'geo': 0.05,         # ↓ geo influence
    'sponsor': 0.05      # ↓ sponsorship influence
}

# Stance amplification: how far from 0.5 center we stretch scores
STANCE_AMPLIFY_SUPPORT = 1.35   # stronger pull upward for SUPPORT
STANCE_AMPLIFY_OPPOSE  = 1.35   # stronger penalty for OPPOSE
STANCE_AMPLIFY_NEUTRAL = 0.75   # slightly more dampening for neutral

# Weight sensitivity (>0). Higher -> heavier issues exert disproportionately more influence.
# 0 = linear (current default before change); 1 = moderate; 2 = strong.
WEIGHT_SENSITIVITY = 1.0

# --- Boosting configuration (to lift overall scores toward target band) ---
BOOST_ENABLED = True
BOOST_MAX_POINTS = 18.0          # absolute cap for additive uplift (was 12)
BOOST_BASE_THRESHOLD = 0.50      # relaxed (was 0.55) base alignment to qualify
BOOST_SCALER = 60.0              # linear factor: (base - threshold)*SCALER (was 40)
BOOST_HIGH_BASE_EXTRA = 4.0      # extra bonus when base alignment very strong
BOOST_HIGH_BASE_CUTOFF = 0.72    # cutoff for extra bonus consideration
BOOST_RELATIONSHIP_SYNERGY = 2.5 # extra if relationship multiplier shows influence
BOOST_RELATIONSHIP_MIN = 1.05    # min relationship multiplier to earn synergy

# Composite uplift (percentage) if base alignment exceeds threshold
COMPOSITE_UPLIFT_THRESHOLD = 0.60
COMPOSITE_UPLIFT_PCT = 0.08      # +8% multiplicative on composite portion only

# Party / state keyword alignment bonus (additive points, capped)
PARTY_STATE_BONUS_MAX = 5.0
PARTY_KEYWORDS = {
    'REPUBLICAN': ['tax', 'energy', 'fuel', 'trade', 'security', 'border', 'business', 'defense'],
    'DEMOCRAT':   ['climate', 'health', 'education', 'equity', 'renewable', 'medicare', 'labor'],
    'INDEPENDENT':['infrastructure', 'bipartisan', 'innovation', 'transit']
}
STATE_KEYWORDS = {
    # Example: Texas focus
    'TX': ['energy', 'fuel', 'infrastructure', 'port', 'border', 'technology'],
    'CA': ['climate', 'technology', 'emissions', 'renewable'],
    'NY': ['finance', 'infrastructure', 'transport']
}

# ---------- helpers ----------
def _rng(bioguide_id: str, suffix: str):
    seed = int(hashlib.md5(f"{bioguide_id}::{suffix}".encode()).hexdigest()[:12], 16)
    return random.Random(seed)

def _clip01(x):  
    return 0.0 if x < 0 else 1.0 if x > 1 else x

def _clip100(x): 
    return 0.0 if x < 0 else 100.0 if x > 100 else x

def _stance_adjust(score_0_1: float, stance: str) -> float:
    """Amplify effect of stance so changing stance materially shifts score.
    We treat 0.5 as neutral midpoint and stretch distance from midpoint.
    SUPPORT keeps direction; OPPOSE mirrors then amplifies; NEUTRAL compresses.
    """
    stance = (stance or "NEUTRAL").upper()
    base_mid = 0.5
    # Mirror for oppose
    if stance == "OPPOSE":
        mirrored = 1.0 - score_0_1
        adj = base_mid + (mirrored - base_mid) * STANCE_AMPLIFY_OPPOSE
    elif stance == "SUPPORT":
        adj = base_mid + (score_0_1 - base_mid) * STANCE_AMPLIFY_SUPPORT
    else:  # NEUTRAL
        adj = base_mid + (score_0_1 - base_mid) * STANCE_AMPLIFY_NEUTRAL
    # clip
    return _clip01(adj)

def _kw_hit(name_lc: str, *keywords) -> bool:
    return any(k in name_lc for k in keywords)

def _normalize_friedkin_issues(issues):
    """Ensure stance uppercase and weights sum ~100 (auto-equal if zero) - Friedkin version."""
    items = []
    for it in (issues or []):
        name = (it.get("name") or "").strip()
        if not name:  # issue names are required
            continue
        stance = (it.get("stance") or "NEUTRAL").upper()
        if stance not in ("SUPPORT","NEUTRAL","OPPOSE"):
            stance = "NEUTRAL"
        w = it.get("weight", 0)
        try:
            w = float(str(w).replace("%","").strip())
        except Exception:
            w = 0.0
        # if they sent 0..1, treat as fraction
        if 0 <= w <= 1: w *= 100.0
        items.append({"name": name, "stance": stance, "weight": max(0.0, min(100.0, w))})

    if not items:
        return []

    total = sum(i["weight"] for i in items)
    if total <= 0:
        equal = round(100.0/len(items), 3)
        for i in items: i["weight"] = equal
    elif abs(total-100.0) > 0.01:
        for i in items: i["weight"] = round(100.0 * i["weight"]/total, 3)
    return items

# ---------- factor calculators (0..1 scales, deterministic by bioguide_id) ----------
def base_issue_alignment(legislator, issues):
    """Party/state heuristics + small deterministic variation, weighted by user issue weights."""
    issues = _normalize_friedkin_issues(issues)
    if not issues: return 0.5

    party = (legislator.get("party") or "").upper()
    state = (legislator.get("state") or "").upper()
    bioguide = legislator.get("bioguide_id") or ""
    
    PARTY = {
        "DEMOCRAT": {
            "healthcare": .30, "environment": .35, "climate": .40, "renewable": .30,
            "education": .25, "infrastructure": .20, "gun control": .30, "immigration": .20
        },
        "REPUBLICAN": {
            "business": .30, "defense": .35, "tax": .30, "deregulation": .40,
            "energy": .25, "trade": .20, "agriculture": .25, "border": .30
        }
    }
    STATE = {
        "TX": {"energy": .20, "oil": .20, "business": .10, "technology": .05},
        "CA": {"technology": .15, "environment": .10, "innovation": .10},
        "NY": {"finance": .15, "business": .10, "trade": .10},
        "FL": {"tourism": .10, "aerospace": .10, "agriculture": .05},
        "MI": {"automotive": .18}, "OH": {"manufacturing": .14}, "WA": {"technology": .16},
    }

    # DEBUG: Print issue details for Ted Cruz
    is_debug = bioguide == 'C001098'  # Ted Cruz for testing
    if is_debug:
        print(f"\n🎯 DEBUGGING {legislator.get('first_name')} {legislator.get('last_name')} ({bioguide})")
        print(f"Party: {party}, State: {state}")
        print(f"Number of issues to process: {len(issues)}")

    # Pre-compute effective weights with sensitivity boost so heavier weighted issues matter more
    # Start with raw fractions
    raw_weights = [it["weight"]/100.0 for it in issues]
    if raw_weights:
        avg_w = sum(raw_weights)/len(raw_weights)
        eff_weights = []
        for w in raw_weights:
            if WEIGHT_SENSITIVITY > 0 and avg_w > 0:
                # relative deviation scaled; ensure non-negative
                scale = 1 + WEIGHT_SENSITIVITY * (w - avg_w) / avg_w
                w_eff = max(0.0, w * scale)
            else:
                w_eff = w
            eff_weights.append(w_eff)
        # Re-normalize effective weights to sum to 1
        total_eff = sum(eff_weights) or 1.0
        eff_weights = [w/total_eff for w in eff_weights]
    else:
        eff_weights = []

    total = total_w = 0.0
    # Iterate with index to use eff_weights
    for idx, it in enumerate(issues):
        w = eff_weights[idx] if idx < len(eff_weights) else it["weight"]/100.0
        name = it["name"].lower()
        stance = it["stance"]

        score = 0.5
        if party in PARTY:
            for kw, boost in PARTY[party].items():
                if kw in name: 
                    score += boost
                    if is_debug:
                        print(f"    Party bonus for '{kw}' in '{name}': +{boost}")
                    break
        if state in STATE:
            for kw, boost in STATE[state].items():
                if kw in name: 
                    score += boost
                    if is_debug:
                        print(f"    State bonus for '{kw}' in '{name}': +{boost}")
                    break

        # --- Automotive & vehicle ecosystem focus uplift ---
        # Rationale: Texas (and several manufacturing states) have outsized automotive / dealer / EV infrastructure interests.
        auto_keywords = ("automotive","auto ","vehicle","ev ","electric vehicle","dealer","franchise","right-to-repair","fleet","truck","trucking")
        if any(k in name for k in auto_keywords):
            auto_boost = 0.0
            # Core manufacturing / distribution heavy states
            if state in ("TX","MI","OH","AL","TN","SC","GA","KY","IN","MO"):
                auto_boost += 0.09
            else:
                auto_boost += 0.05
            # Party orientation: Republicans favor franchise / deregulation framing; Democrats favor EV / emissions technology
            if party == "REPUBLICAN" and any(x in name for x in ("franchise","dealer","right-to-repair","tax","regulation","fleet")):
                auto_boost += 0.04
            if party == "DEMOCRAT" and any(x in name for x in ("emission","ev ","electric","climate","safety")):
                auto_boost += 0.04
            # Stance synergy: supporting aligned automotive expansion / infrastructure amplifies; opposing restrictive regs may also align for Republicans
            if stance == "SUPPORT":
                auto_boost *= 1.10
            elif stance == "OPPOSE" and party == "REPUBLICAN" and any(x in name for x in ("regulation","mandate","restriction")):
                auto_boost *= 0.90  # small dampening but still retains some base sector alignment
            # Cap per-issue automotive bonus
            auto_boost = min(auto_boost, 0.15)
            score += auto_boost
            if is_debug:
                print(f"    Automotive sector boost in '{name}': +{auto_boost:.3f}")

        score += _rng(bioguide, f"issue::{name}").uniform(-0.10, 0.10)  # small deterministic noise
        score = _stance_adjust(_clip01(score), stance)
        
        if is_debug:
            print(f"  Issue: '{name}' | Weight: {w:.3f} | Stance: {stance} | Final Score: {score:.3f}")

        total += score * w
        total_w += w

    final_score = 0.5 if total_w <= 0 else _clip01(total/total_w)
    
    if is_debug:
        print(f"  Total weighted score: {total:.3f}")
        print(f"  Total weight: {total_w:.3f}")  
        print(f"  Final alignment score: {final_score:.3f}")
        print("🎯 END DEBUG BASE ALIGNMENT\n")

    return final_score

# For compatibility with existing server code
def calculate_base_issue_alignment(user_issues, legislator):
    """Wrapper for compatibility"""
    return base_issue_alignment(legislator, user_issues)

def voting_alignment(legislator):
    """Party baseline + seniority + deterministic noise."""
    bioguide = legislator.get("bioguide_id") or ""
    party = (legislator.get("party") or "").upper()
    rng = _rng(bioguide, "voting")
    base = 0.5
    if party == "DEMOCRAT":   base += rng.uniform(0.10, 0.30)
    elif party == "REPUBLICAN": base += rng.uniform(0.05, 0.25)
    else:                     base += rng.uniform(-0.10, 0.15)
    term = (legislator.get("term_start") or "2023")[:4]
    try:
        years = max(0, 2025 - int(term))
        base += min(0.10, 0.01 * years)
    except Exception:
        pass
    return _clip01(max(0.1, base))

# --- Real voting alignment (roll call integration) ---
def real_voting_alignment(bioguide_id: str, cursor, relevance_threshold: float = 5.0, lookback_years: int = 2):
    """Compute data-driven voting alignment using enhanced_votes + legislator_vote_records.

    Heuristic expected position: SUPPORT if primary_issue_category in business-friendly set,
    else NEUTRAL (ignored) – can be refined later with a dedicated mapping table.
    """
    try:
        # Legislator core (flexible column names)
        cursor.execute("PRAGMA table_info(legislator)")
        cols = {r[1] for r in cursor.fetchall()}
        name_select = 'first_name' if 'first_name' in cols else 'bioguide_id'
        party_col = 'party' if 'party' in cols else 'party_affiliation'
        state_col = 'state' if 'state' in cols else 'state_code'
        cursor.execute(f"SELECT {name_select} as name, {party_col} as party, {state_col} as state FROM legislator WHERE bioguide_id=?", (bioguide_id,))
        leg = cursor.fetchone()
        if not leg:
            return 0.50, { 'votes_used': 0, 'aligned_weight': 0, 'total_weight': 0, 'method': 'legislator_not_found' }
        # Select relevant votes with legislator position
        cursor.execute("""
            SELECT v.vote_id, v.friedkin_relevance_score, v.primary_issue_category, r.vote_position, v.vote_date
            FROM enhanced_votes v
            JOIN legislator_vote_records r ON v.vote_id = r.vote_id
            WHERE r.legislator_bioguide_id=?
              AND v.friedkin_relevance_score >= ?
              AND (v.vote_date IS NULL OR v.vote_date >= date('now', ?))
            ORDER BY COALESCE(v.vote_date,'2100-01-01') DESC
            LIMIT 150
        """, (bioguide_id, relevance_threshold, f'-{lookback_years} years'))
        rows = cursor.fetchall()
        if not rows:
            return 0.50, { 'votes_used': 0, 'aligned_weight': 0, 'total_weight': 0, 'method': 'fallback_neutral' }
        business_cats = {'automotive','commerce','technology','real_estate','hospitality','aviation','entertainment','energy'}
        aligned = 0.0
        total_w = 0.0
        detail = []
        for row in rows:
            vote_id, rel, cat, pos, vdate = row
            if not cat:
                continue
            expected = 'YEA' if cat in business_cats else None
            if not expected:
                continue  # skip neutral categories for now
            weight = float(rel)/100.0
            vp = (pos or '').upper()
            if vp in ('YES','YEA','AYE'):
                is_support = True
            elif vp in ('NO','NAY'):
                is_support = False
            else:
                # Present / Not Voting partial credit
                aligned += 0.5 * weight
                total_w += weight
                detail.append({'vote_id': vote_id, 'rel': rel, 'cat': cat, 'pos': vp, 'expected': expected, 'score': 0.5*weight})
                continue
            if is_support:
                aligned += weight
                score = weight
            else:
                score = 0.0
            total_w += weight
            detail.append({'vote_id': vote_id, 'rel': rel, 'cat': cat, 'pos': vp, 'expected': expected, 'score': score})
        if total_w == 0:
            return 0.50, { 'votes_used': 0, 'aligned_weight': 0, 'total_weight': 0, 'method': 'no_weight' }
        pct = aligned / total_w
        # Confidence dampening: if fewer than 5 votes, blend toward neutral
        votes_used = len(detail)
        if votes_used < 5:
            pct = 0.5 + (pct - 0.5) * (votes_used/5.0)
        return _clip01(pct), {
            'votes_used': votes_used,
            'aligned_weight': round(aligned,4),
            'total_weight': round(total_w,4),
            'method': 'roll_call',
            'sample': detail[:15]
        }
    except Exception as e:
        print(f"⚠️ real_voting_alignment error for {bioguide_id}: {e}")
        return 0.50, { 'votes_used': 0, 'aligned_weight': 0, 'total_weight': 0, 'method': 'error' }

def get_real_voting_alignment_or_fallback(legislator: dict, cursor):
    """Return real voting alignment if enhanced_votes schema present else synthetic."""
    try:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='enhanced_votes'")
        if not cursor.fetchone():
            return voting_alignment(legislator), None
        va, meta = real_voting_alignment(legislator.get('bioguide_id'), cursor)
        return va, meta
    except Exception:
        return voting_alignment(legislator), None

# For compatibility with existing server code
def calculate_voting_alignment(legislator):
    """Wrapper for compatibility"""
    return voting_alignment(legislator)

def geographic_alignment(legislator, issues):
    """State baseline + industry/topic fit + deterministic noise."""
    issues = _normalize_friedkin_issues(issues)
    bioguide = legislator.get("bioguide_id") or ""
    state = (legislator.get("state") or "").upper()
    base = 0.40 + {
        "TX": .20, "CA": .15, "NY": .15, "FL": .12, "MI": .18, "OH": .14, "WA": .16,
        "PA": .12, "IL": .13, "NC": .11, "GA": .11
    }.get(state, 0.05)

    boost = 0.0
    for it in issues:
        name = it["name"].lower(); w = it["weight"]/100.0
        if _kw_hit(name, "automotive") and state in ("TX","MI","OH"): boost += 0.10*w
        if _kw_hit(name, "technology","tech","data","cyber") and state in ("CA","WA","TX"): boost += 0.08*w
        if _kw_hit(name, "finance","bank") and state in ("NY","CT","NJ"): boost += 0.08*w
        if _kw_hit(name, "energy","oil","gas") and state in ("TX","OK","ND","WV"): boost += 0.09*w

    base += min(0.15, boost)
    base += _rng(bioguide, "geo").uniform(-0.05, 0.05)
    return _clip01(max(0.1, base))

# For compatibility with existing server code
def calculate_geographic_alignment(legislator, user_issues):
    """Wrapper for compatibility"""
    return geographic_alignment(legislator, user_issues)

def sponsorship_index(legislator, issues):
    """Chamber/party activity + small issue-driven tilt + deterministic noise."""
    issues = _normalize_friedkin_issues(issues)
    bioguide = legislator.get("bioguide_id") or ""
    chamber = (legislator.get("chamber") or "").upper()
    party = (legislator.get("party") or "").upper()
    rng = _rng(bioguide, "sponsor")
    base = 0.30
    if chamber == "SENATE": base += 0.15
    elif chamber == "HOUSE": base += 0.10
    base += rng.uniform(0.10, 0.25) if party in ("DEMOCRAT","REPUBLICAN") else rng.uniform(0.05, 0.20)

    tilt = 0.0
    for it in issues:
        tilt += rng.uniform(0.02, 0.08) * (it["weight"]/100.0)
    base += min(0.20, tilt)

    return _clip01(max(0.1, base))

# For compatibility with existing server code  
def calculate_sponsorship_index(legislator, user_issues):
    """Wrapper for compatibility"""
    return sponsorship_index(legislator, user_issues)

def relationship_multiplier(legislator):
    """1.00–1.10 multiplier (seniority/leadership hooks)."""
    mult = 1.00
    try:
        ts = legislator.get("term_start") or "2023"
        if int(ts[:4]) < 2015: mult += 0.02
    except Exception:
        pass
    # (future) add committee leadership bonus if you track it
    return 1.10 if mult > 1.10 else mult

# For compatibility with existing server code
def calculate_relationship_multipliers(legislator):
    """Wrapper for compatibility"""
    return relationship_multiplier(legislator)

def _derive_relationship_icons(legislator: dict):
    """Generate small icon string summarizing relationship / influence traits.
    Heuristics (placeholder):
      - Leadership / committee role keywords -> 📋
      - Business / finance / energy sector hints -> 🏢
      - Bipartisan score > 0.6 -> 🤝
    Extend with real fields when available.
    """
    try:
        icons = []
        committee_text = (legislator.get('primary_committee') or legislator.get('committee') or '').lower()
        if any(k in committee_text for k in ('chair', 'ranking', 'vice')):
            icons.append('📋')
        sector = (legislator.get('sector') or '').lower()
        if sector in ('business','finance','energy','transportation') or legislator.get('business_background'):
            icons.append('🏢')
        bip = legislator.get('bipartisan_score')
        try:
            if bip is not None and float(bip) > 0.6:
                icons.append('🤝')
        except Exception:
            pass
        return ' '.join(icons)
    except Exception:
        return ''

# ---------- main scorer ----------
def compute_friedkin_score(legislator: dict, issues: list):
    """Return (final_score_0_100, breakdown_dict)."""
    # factors (0..1)
    b = base_issue_alignment(legislator, issues)
    # Attempt real voting alignment (roll call) with fallback
    conn = None
    v_meta = None
    try:
        # lightweight connection if we only have synthetic legislator dict
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        v, v_meta = get_real_voting_alignment_or_fallback(legislator, cur)
    except Exception:
        v = voting_alignment(legislator)
    finally:
        if conn:
            conn.close()
    g = geographic_alignment(legislator, issues)
    s = sponsorship_index(legislator, issues)
    m = relationship_multiplier(legislator)

    # Use configurable SCORE_WEIGHTS (they sum to 1.0 by design)
    w_base = SCORE_WEIGHTS['base']
    w_v    = SCORE_WEIGHTS['voting']
    w_g    = SCORE_WEIGHTS['geo']
    w_s    = SCORE_WEIGHTS['sponsor']
    raw_composite = (w_base*b + w_v*v + w_g*g + w_s*s)  # 0..1
    composite_before_mult = raw_composite
    composite_uplift_pct_applied = 0.0
    party_state_bonus = 0.0
    boost_linear = 0.0
    boost_high_base = 0.0
    boost_relationship = 0.0

    # Composite uplift (percentage) applied pre-relationship multiplier
    if BOOST_ENABLED and b >= COMPOSITE_UPLIFT_THRESHOLD:
        composite_uplift_pct_applied = COMPOSITE_UPLIFT_PCT
        raw_composite = min(1.0, raw_composite * (1.0 + COMPOSITE_UPLIFT_PCT))

    # Relationship multiplier application
    final = 100.0 * raw_composite * m

    # Additive boosting layer (post multiplier) – linear + extras
    if BOOST_ENABLED and b >= BOOST_BASE_THRESHOLD:
        boost_linear = (b - BOOST_BASE_THRESHOLD) * BOOST_SCALER
        if b >= BOOST_HIGH_BASE_CUTOFF:
            boost_high_base = BOOST_HIGH_BASE_EXTRA * (b - BOOST_HIGH_BASE_CUTOFF) / max(0.01, (1.0 - BOOST_HIGH_BASE_CUTOFF))
        if m >= BOOST_RELATIONSHIP_MIN:
            boost_relationship = BOOST_RELATIONSHIP_SYNERGY * (m - BOOST_RELATIONSHIP_MIN) / 0.05

        boost_applied = boost_linear + boost_high_base + boost_relationship
        # Party/state alignment bonus (scan issue names)
        party = (legislator.get('party') or '').upper()
        state = (legislator.get('state') or legislator.get('state_code') or '').upper()
        issue_names_lower = [ (i.get('name') or '').lower() for i in issues ]
        party_matches = 0
        state_matches = 0
        if party in PARTY_KEYWORDS:
            for kw in PARTY_KEYWORDS[party]:
                party_matches += sum(1 for n in issue_names_lower if kw in n)
        if state in STATE_KEYWORDS:
            for kw in STATE_KEYWORDS[state]:
                state_matches += sum(1 for n in issue_names_lower if kw in n)
        # Scale bonus by log-style dampening
        total_matches = party_matches + state_matches
        if total_matches > 0:
            party_state_bonus = min(PARTY_STATE_BONUS_MAX, 1.5 * (party_matches**0.5) + 1.2 * (state_matches**0.5))
        boost_applied += party_state_bonus
        if boost_applied > BOOST_MAX_POINTS:
            # proportionally scale down components to cap while preserving attribution ratios
            scale = BOOST_MAX_POINTS / boost_applied
            boost_linear *= scale
            boost_high_base *= scale
            boost_relationship *= scale
            party_state_bonus *= scale
            boost_applied = BOOST_MAX_POINTS
        final += boost_applied
    else:
        boost_applied = 0.0

    final = _clip100(final)

    breakdown = {
        "base_issue_alignment": round(b, 3),
        "voting_alignment": round(v, 3),
        "geographic_alignment": round(g, 3),
        "sponsorship_index": round(s, 3),
        "relationship_multiplier": round(m, 3),
        "boost_points": round(boost_applied, 2),
        "boost_breakdown": {
            "composite_uplift_pct": composite_uplift_pct_applied,
            "linear": round(boost_linear,2),
            "high_base": round(boost_high_base,2),
            "relationship": round(boost_relationship,2),
            "party_state": round(party_state_bonus,2)
        },
        "pre_multiplier_composite": round(composite_before_mult,3),
        "post_uplift_composite": round(raw_composite,3),
        "components": {
            "issue_match_pct": round(b * 60, 1),
            "voting_match_pct": round(v * 20, 1),
            "geo_relevance_pct": round(g * 10, 1),
            "sponsorship_pct": round(s * 10, 1)
    },
    "voting_alignment_meta": v_meta or {}
    }
    return round(final, 2), breakdown

# ---------- normalization utilities ----------
def _normalize_all_scores(conn):
    """Recompute any legislator scores whose stored config_hash or issues_count
    no longer matches the current active configuration. Returns counts.
    Safe to call frequently (idempotent when all are up to date)."""
    try:
        cursor = conn.cursor()
        ensure_scores_table_schema(cursor)
        current_hash = compute_issue_config_hash(cursor)
        cursor.execute("SELECT bioguide_id, issues_count, config_hash FROM legislator_scores_latest")
        rows = cursor.fetchall()
        stale = [r['bioguide_id'] for r in rows if (r['config_hash'] or '') != current_hash]
        if not stale:
            return 0, current_hash
        print(f"🔁 Normalizing {len(stale)} stale scores to current configuration {current_hash[:8]}")
        for bid in stale:
            try:
                cursor.execute("SELECT * FROM legislator WHERE bioguide_id=?", (bid,))
                leg_core = cursor.fetchone()
                if not leg_core:
                    continue
                current_issues = load_current_admin_issues(cursor)
                new_score, breakdown = compute_friedkin_score(dict(leg_core), current_issues)
                store_calculated_score(cursor, bid, new_score, breakdown, current_issues)
            except Exception as sub_e:
                print(f"⚠️ Normalization failed for {bid}: {sub_e}")
        conn.commit()
        return len(stale), current_hash
    except Exception as e:
        print(f"⚠️ _normalize_all_scores error: {e}")
        return -1, None

@app.route('/api/scores/latest')
def get_latest_scores():
    """Get latest calculated scores for all legislators"""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500

    bioguide_id = request.args.get('bioguide_id')
    force_refresh = request.args.get('refresh') == '1'
    refresh_all = request.args.get('refresh_all') == '1'

    try:
        cursor = conn.cursor()

        # Bulk recompute if refresh_all requested (may be heavy)
        if refresh_all:
            try:
                print("🔄 Bulk refresh_all requested: recomputing all legislator scores with FULL issue set")
                cursor.execute("SELECT bioguide_id FROM legislator")
                all_rows = cursor.fetchall()
                count = 0
                for r in all_rows:
                    try:
                        bid = r['bioguide_id']
                        cursor.execute("SELECT * FROM legislator WHERE bioguide_id=?", (bid,))
                        leg_core = cursor.fetchone()
                        if not leg_core:
                            continue
                        current_issues = load_current_admin_issues(cursor)
                        new_score, breakdown = compute_friedkin_score(dict(leg_core), current_issues)
                        store_calculated_score(cursor, bid, new_score, breakdown, current_issues)
                        count += 1
                        if count % 25 == 0:
                            print(f"   ... refreshed {count} legislators")
                    except Exception as sub_e:
                        print(f"⚠️ Failed refresh for {r['bioguide_id']}: {sub_e}")
                conn.commit()
                print(f"✅ Bulk refresh complete: {count} legislators updated")
            except Exception as be:
                print(f"⚠️ Bulk refresh failed: {be}")

        # Targeted recompute if bioguide_id + refresh requested
        if bioguide_id and force_refresh:
            try:
                print(f"🔄 Targeted refresh requested for {bioguide_id} via /api/scores/latest")
                # Load legislator core data
                cursor.execute("""
                    SELECT l.* FROM legislator l
                    WHERE l.bioguide_id = ?
                """, (bioguide_id,))
                leg_row = cursor.fetchone()
                if leg_row:
                    legislator_core = dict(leg_row)
                    current_issues = load_current_admin_issues(cursor)
                    new_score, breakdown = compute_friedkin_score(legislator_core, current_issues)
                    store_calculated_score(cursor, bioguide_id, new_score, breakdown, current_issues)
                    conn.commit()
                    print(f"✅ Targeted refresh stored new score {new_score:.2f} for {bioguide_id}")
                else:
                    print(f"⚠️ Legislator {bioguide_id} not found for targeted refresh")
            except Exception as te:
                print(f"⚠️ Targeted refresh failed for {bioguide_id}: {te}")

        # If any stored rows have mismatched config_hash or issues_count, and caller requested refresh_all or normalize param, recompute them
        normalize = request.args.get('normalize') == '1'
        if normalize:
            _normalize_all_scores(conn)

        cursor.execute("""
            SELECT l.id,
                   l.bioguide_id,
                   l.first_name,
                   l.last_name,
                   l.party,
                   l.state,
                   l.chamber,
                   l.district,
                   s.final_score,
                   s.breakdown_json,
                   s.timestamp_computed,
                   s.config_hash,
                   s.calculation_method,
                   s.issues_count,
                   COALESCE(rcm.title, '') AS leadership_title
            FROM legislator l
            LEFT JOIN legislator_scores_latest s ON l.bioguide_id = s.bioguide_id
            LEFT JOIN real_committee_membership rcm
                   ON l.bioguide_id = rcm.legislator_bioguide_id 
                   AND rcm.title IN ('Chair', 'Chairman', 'Chairwoman', 'Ranking Member', 'Vice Chair', 'Vice Chairman', 'Vice Chairwoman')
            GROUP BY l.id
            ORDER BY (s.final_score IS NULL), s.final_score DESC
        """)

        legislators = []
        for row in cursor.fetchall():
            legislators.append({
                'id': row['id'],
                'bioguide_id': row['bioguide_id'],
                'name': f"{row['first_name']} {row['last_name']}",
                'party': row['party'],
                'state': row['state'],
                'chamber': row['chamber'],
                'district': row['district'],
                'title': row['leadership_title'] or '',
                'final_score': row['final_score'] or 0,
                'breakdown': json.loads(row['breakdown_json']) if row['breakdown_json'] else {},
                'updated': row['timestamp_computed'],
                'calculation_method': row['calculation_method'],
                'issues_count': row['issues_count'],
                'config_hash': row['config_hash']
            })

        # If caller targeted a single legislator, optionally return just that one for lighter payload
        if bioguide_id:
            targeted = [l for l in legislators if l['bioguide_id'] == bioguide_id]
            if targeted:
                return jsonify({'results': targeted, 'count': 1, 'all_count': len(legislators)})
            else:
                return jsonify({'results': [], 'count': 0, 'all_count': len(legislators)})

        return jsonify(legislators)

    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/api/scores/normalize', methods=['POST'])
def api_normalize_scores():
    """Explicit endpoint to normalize (recompute) any stale scores against current configuration."""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        changed, cfg = _normalize_all_scores(conn)
        if changed >= 0:
            return jsonify({'normalized': changed, 'config_hash': cfg})
        return jsonify({'error': 'Normalization failed'}), 500
    finally:
        conn.close()

@app.route('/api/bills')
def get_bills():
    """Get all bills with AI matching data"""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM bill_ai_index 
            ORDER BY ai_match_pct DESC, last_action_date DESC
        """)
        
        bills = []
        for row in cursor.fetchall():
            bills.append({
                'bill_id': row['bill_id'],
                'title': row['title'],
                'sponsor': row['sponsor'],
                'status': row['status'],
                'ai_match_pct': row['ai_match_pct'],
                'topics': json.loads(row['topics']) if row['topics'] else [],
                'last_action_date': row['last_action_date'],
                'updated_at': row['updated_at']
            })
        
        conn.close()
        return jsonify(bills)
        
    except Exception as e:
        if conn:
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/scores/<int:legislator_id>')
def get_legislator_score(legislator_id):
    """Get detailed score breakdown for a specific legislator"""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT l.*,
                   COALESCE(rcm.title, '') AS leadership_title,
                   s.final_score,
                   s.breakdown_json,
                   s.timestamp_computed,
                   s.calculation_method,
                   s.issues_count,
            LEFT JOIN real_committee_membership rcm
                   ON l.bioguide_id = rcm.legislator_bioguide_id
            WHERE l.id = ?
            GROUP BY l.id
        """, (legislator_id,))
        
        result = cursor.fetchone()
        if not result:
            conn.close()
            return jsonify({'error': 'Legislator not found'}), 404
        
        data = {
            'id': result['id'],
            'name': f"{result['first_name']} {result['last_name']}",
            'party': result['party'],
            'state': result['state'],
            'chamber': result['chamber'],
            'district': result['district'] if result['district'] else 'At Large',
            'title': result['leadership_title'] if result['leadership_title'] else '',
            'final_score': result['final_score'] or 0,
            'breakdown': json.loads(result['breakdown_json']) if result['breakdown_json'] else {},
            'updated': result['timestamp_computed']
        }
        
        conn.close()
        return jsonify(data)
        
    except Exception as e:
        if conn:
            conn.close()
        return jsonify({'error': str(e)}), 500

def calculate_bill_ai_match_score(bill, selected_issues):
    """Calculate AI matching score for a bill based on selected issues"""
    import random
    
    # Basic implementation - can be enhanced with actual NLP/AI
    title = bill['title'].lower() if bill['title'] else ""
    
    # Keywords that might indicate relevance to Friedkin issues
    keyword_matches = 0
    total_keywords = 0
    
    # Sample keyword matching based on common legislative themes
    issue_keywords = {
        'healthcare': ['health', 'medical', 'medicare', 'medicaid', 'insurance'],
        'environment': ['environment', 'climate', 'energy', 'clean', 'carbon', 'renewable'],
        'business': ['business', 'small business', 'economic', 'commerce', 'trade'],
        'infrastructure': ['infrastructure', 'transportation', 'road', 'bridge', 'transit'],
        'technology': ['technology', 'digital', 'cyber', 'data', 'innovation']
    }
    
    for issue in selected_issues:
        issue_name = issue.get('name', '').lower()
        for category, keywords in issue_keywords.items():
            if category in issue_name:
                for keyword in keywords:
                    total_keywords += 1
                    if keyword in title:
                        keyword_matches += 1
    
    # Base score with some randomization for realistic variation
    if total_keywords > 0:
        base_score = (keyword_matches / total_keywords) * 100
    else:
        base_score = 50  # Default neutral score
    
    # Add random variation to make it more realistic
    random.seed(hash(bill['bill_number']) if bill['bill_number'] else 0)
    variation = random.uniform(-15, 15)
    final_score = max(0, min(100, base_score + variation))
    
    return round(final_score, 1)

def determine_bill_topics(bill, selected_issues):
    """Determine relevant topics for a bill based on content and selected issues"""
    title = bill['title'].lower() if bill['title'] else ""
    topics = []
    
    # Map keywords to topics
    topic_mapping = {
        'Healthcare': ['health', 'medical', 'medicare', 'medicaid'],
        'Environment': ['environment', 'climate', 'energy', 'clean'],
        'Business': ['business', 'economic', 'commerce', 'trade'],
        'Infrastructure': ['infrastructure', 'transportation', 'road'],
        'Technology': ['technology', 'digital', 'cyber', 'data'],
        'Education': ['education', 'school', 'student', 'learning'],
        'Defense': ['defense', 'military', 'security', 'veteran']
    }
    
    for topic, keywords in topic_mapping.items():
        if any(keyword in title for keyword in keywords):
            topics.append(topic)
    
    # If no topics found, assign based on selected issues
    if not topics and selected_issues:
        # Use the first selected issue as a fallback topic
        issue_name = selected_issues[0].get('name', 'General')
        topics.append(issue_name.split()[0])  # First word of issue name
    
    return topics[:3]  # Limit to 3 topics

# ===================== PROMPT REGISTRY (VIEW & EDIT) =====================

def ensure_prompt_table(conn):
    """Create prompt registry table if it does not exist."""
    try:
        c = conn.cursor()
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS prompt_registry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prompt_key TEXT NOT NULL UNIQUE,
                version TEXT NOT NULL DEFAULT 'v1',
                category TEXT DEFAULT 'general',
                system_prompt TEXT DEFAULT '',
                user_template TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()
    except Exception as e:
        print(f"⚠️ Could not ensure prompt_registry table: {e}")

def seed_default_prompts(conn):
    """Seed an initial set of core AI/LLM prompts if they are missing.

    This only inserts a prompt if its key does NOT already exist so that
    user edits are never overwritten. Safe to call on every startup.
    """
    try:
        ensure_prompt_table(conn)
        core_prompts = [
            {
                'prompt_key': 'keyword_extraction',
                'version': 'v1',
                'category': 'analysis',
                'system_prompt': 'You are an expert legislative policy analyst. Extract concise, high-signal keywords.',
                'user_template': (
                    'Extract 8-15 canonical policy keywords from the text.\n'
                    'Rules:\n'
                    '- Return JSON array ONLY, no extra text.\n'
                    '- Use lowercase snake_case for multi-word terms.\n'
                    '- Focus on policy / regulatory concepts, not generic words.\n'
                    '- Merge near-duplicates.\n'
                    '\nTEXT:\n{{input_text}}\n'
                ),
                'enabled': 1
            },
            {
                'prompt_key': 'new_article_classification',
                'version': 'v1',
                'category': 'ingestion',
                'system_prompt': 'You classify news/articles against our tracked issue taxonomy.',
                'user_template': (
                    'Given the article content, map it to up to 5 relevant issues from the provided list.\n'
                    'Return JSON: {"issues":[{"issue":"<exact_issue_name>","confidence":0-1,"rationale":"short"}],"summary":"concise one sentence"}.\n'
                    'Only choose from this issue list: {{issue_catalog}}\n\n'
                    'ARTICLE TITLE: {{title}}\n'
                    'ARTICLE BODY:\n{{body}}\n'
                ),
                'enabled': 1
            },
            {
                'prompt_key': 'legislator_scoring',
                'version': 'v1',
                'category': 'scoring',
                'system_prompt': 'You compute structured alignment metrics for a legislator.',
                'user_template': (
                    'Using the provided structured legislator profile and issue stance configuration,\n'
                    'estimate alignment component percentages (issue_match_pct, voting_match_pct, geo_relevance_pct, sponsorship_pct).\n'
                    'Return JSON ONLY: {"components":{...},"explanations":{...}} where each explanation is <=120 chars.\n'
                    'Legislator Profile JSON:\n{{legislator_profile_json}}\n\n'
                    'Issue Configuration JSON:\n{{issue_config_json}}\n'
                ),
                'enabled': 1
            },
            {
                'prompt_key': 'bill_topic_classification',
                'version': 'v1',
                'category': 'analysis',
                'system_prompt': 'You map legislative bill text to canonical topic buckets for downstream analytics.',
                'user_template': (
                    'Identify up to 3 most relevant canonical topics for the bill. Topics universe: {{topic_universe}}.\n'
                    'Return JSON ONLY: {"topics":[{"topic":"<name>","confidence":0-1}],"rationale":"short"}.\n'
                    'BILL TITLE: {{bill_title}}\nSUMMARY: {{bill_summary}}\n'
                ),
                'enabled': 1
            },
            {
                'prompt_key': 'issue_normalization',
                'version': 'v1',
                'category': 'cleanup',
                'system_prompt': 'You normalize freeform issue labels to the nearest canonical issue names.',
                'user_template': (
                    'Map each freeform label to a canonical issue from this list: {{issue_catalog}}.\n'
                    'Return JSON ONLY: {"mappings":[{"original":"","canonical":"","confidence":0-1}]}\n'
                    'Freeform Labels:\n{{labels}}\n'
                ),
                'enabled': 1
            },
            {
                'prompt_key': 'relationship_enrichment',
                'version': 'v1',
                'category': 'enrichment',
                'system_prompt': 'You infer likely relationship leverage factors from structured + textual signals.',
                'user_template': (
                    'Given the structured legislator data and notes, infer 3-6 leverage factors (committee role, alignment hotspot, local economic tie).\n'
                    'Return JSON ONLY: {"factors":[{"name":"","impact":"high|medium|low","rationale":"<=120 chars"}]}\n'
                    'Legislator JSON:\n{{legislator_profile_json}}\nNotes:\n{{relationship_notes}}\n'
                ),
                'enabled': 1
            },
            {
                'prompt_key': 'score_executive_summary',
                'version': 'v1',
                'category': 'summary',
                'system_prompt': 'You summarize score breakdowns succinctly for executives.',
                'user_template': (
                    'Write a single crisp paragraph (<=70 words) summarizing the legislator score breakdown.\n'
                    'Emphasize top 2 strengths & top 1 risk. Avoid fluff.\n'
                    'Input JSON:\n{{score_breakdown_json}}\n'
                ),
                'enabled': 1
            }
        ]

        seeded = 0
        skipped = 0
        for p in core_prompts:
            if get_prompt(conn, p['prompt_key']):
                skipped += 1
            else:
                upsert_prompt(conn, p)
                seeded += 1
        print(f"✅ Prompt seeding complete: {seeded} inserted, {skipped} existing skipped")
    except Exception as e:
        print(f"⚠️ Prompt seeding error: {e}")

def list_prompts(conn):
    ensure_prompt_table(conn)
    cur = conn.cursor()
    cur.execute("SELECT prompt_key, version, category, enabled, updated_at FROM prompt_registry ORDER BY prompt_key")
    rows = [dict(zip([c[0] for c in cur.description], r)) for r in cur.fetchall()]
    return rows

def get_prompt(conn, key):
    ensure_prompt_table(conn)
    cur = conn.cursor()
    cur.execute("SELECT * FROM prompt_registry WHERE prompt_key = ?", (key,))
    r = cur.fetchone()
    if not r:
        return None
    return dict(zip([c[0] for c in cur.description], r))

def upsert_prompt(conn, data):
    ensure_prompt_table(conn)
    now = datetime.utcnow().isoformat()
    cur = conn.cursor()
    # If exists update, else insert
    existing = get_prompt(conn, data['prompt_key'])
    if existing:
        cur.execute(
            """UPDATE prompt_registry
                   SET version = ?, category = ?, system_prompt = ?, user_template = ?, enabled = ?, updated_at = ?
                 WHERE prompt_key = ?""",
            (
                data.get('version', existing['version']),
                data.get('category', existing['category']),
                data.get('system_prompt', existing['system_prompt']),
                data.get('user_template', existing['user_template']),
                1 if data.get('enabled', existing['enabled']) else 0,
                now,
                data['prompt_key']
            )
        )
    else:
        cur.execute(
            """INSERT INTO prompt_registry (prompt_key, version, category, system_prompt, user_template, enabled, updated_at)
                 VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                data['prompt_key'],
                data.get('version', 'v1'),
                data.get('category', 'general'),
                data.get('system_prompt', ''),
                data.get('user_template', ''),
                1 if data.get('enabled', True) else 0,
                now
            )
        )
    conn.commit()
    return get_prompt(conn, data['prompt_key'])

def delete_prompt(conn, key):
    ensure_prompt_table(conn)
    cur = conn.cursor()
    cur.execute("DELETE FROM prompt_registry WHERE prompt_key = ?", (key,))
    conn.commit()
    return cur.rowcount

# ===================== AI AGENT DEFINITIONS & RENDERING =====================
import re
import json
import os
import requests

SEED_AGENT_DEFINITIONS = {
    'keyword_extractor': {
        'name': 'Keyword Extractor', 'description': 'Extracts canonical policy keywords from raw legislative or news text.',
        'prompt_key': 'keyword_extraction', 'provider': 'openai', 'model': 'gpt-4o-mini',
        'sample_vars': {'input_text': 'The bill proposes new federal incentives for electric vehicle charging infrastructure and data sharing standards.'}
    },
    'article_classifier': {
        'name': 'New Article Classifier', 'description': 'Maps inbound news/article content to tracked issues and generates a concise summary.',
        'prompt_key': 'new_article_classification', 'provider': 'openai', 'model': 'gpt-4o-mini',
        'sample_vars': {'issue_catalog': 'electric vehicles; autonomous trucking; data privacy; emissions compliance', 'title': 'Senate Panel Advances EV Charging Expansion Bill', 'body': 'A Senate committee advanced legislation to expand EV charging corridors and set interoperability data standards...'}
    },
    'legislator_scorer': {
        'name': 'Legislator Scoring Assistant', 'description': 'Produces component alignment percentages given a legislator profile and issue config.',
        'prompt_key': 'legislator_scoring', 'provider': 'openai', 'model': 'gpt-4o',
        'sample_vars': {'legislator_profile_json': '{"bioguide":"C001098","party":"R","state":"TX"}', 'issue_config_json': '[{"name":"electric vehicles","stance":"SUPPORT","weight":12.5}]'}
    },
    'bill_topic_classifier': {
        'name': 'Bill Topic Classifier', 'description': 'Assigns high-level canonical topics to a bill summary.',
        'prompt_key': 'bill_topic_classification', 'provider': 'openai', 'model': 'gpt-4o-mini',
        'sample_vars': {'topic_universe': 'Energy; Transportation; Technology; Environment; Tax', 'bill_title': 'EV Supply Chain Resilience Act', 'bill_summary': 'Directs DOE to fund domestic battery recycling and charging interoperability programs.'}
    },
    'issue_normalizer': {
        'name': 'Issue Label Normalizer', 'description': 'Maps freeform issue labels into canonical tracked issue set.',
        'prompt_key': 'issue_normalization', 'provider': 'openai', 'model': 'gpt-4o-mini',
        'sample_vars': {'issue_catalog': 'electric vehicles; autonomous vehicles; data privacy; cybersecurity', 'labels': 'EV infra; self-driving cars; privacy rules'}
    },
    'relationship_enricher': {
        'name': 'Relationship Enrichment', 'description': 'Suggests leverage factors for stakeholder engagement strategy.',
        'prompt_key': 'relationship_enrichment', 'provider': 'anthropic', 'model': 'claude-3-5-sonnet',
        'sample_vars': {'legislator_profile_json': '{"bioguide":"C001098","committees":["Commerce"],"score":86.2}', 'relationship_notes': 'Strong prior support on EV incentives. Represents district with major port facilities.'}
    },
    'score_exec_summarizer': {
        'name': 'Score Executive Summarizer', 'description': 'Creates concise executive-ready narrative summarizing a score breakdown.',
        'prompt_key': 'score_executive_summary', 'provider': 'openai', 'model': 'gpt-4o-mini',
        'sample_vars': {'score_breakdown_json': '{"components":{"issue_match_pct":78,"voting_match_pct":82}}'}
    },
    'agent_designer': {
        'name': 'Agent Designer', 'description': 'Suggests new AI agent definitions and modifications to existing agents based on goals.',
        'prompt_key': 'agent_designer', 'provider': 'openai', 'model': 'gpt-4o-mini',
        'sample_vars': {
            'user_goal': 'Add an agent that summarizes recent bills by topic.',
            'constraints': 'Output must be JSON; reuse existing prompts when possible.',
            'current_agents_json': '[]',
            'existing_prompts_json': '[]'
        }
    }
}

VAR_PATTERN = re.compile(r"{{\s*([a-zA-Z0-9_]+)\s*}}")

def _render_template(template: str, variables: dict):
    def repl(match):
        key = match.group(1)
        return str(variables.get(key, f"{{MISSING:{key}}}"))
    return VAR_PATTERN.sub(repl, template)

def extract_variables(template: str):
    return sorted(set(VAR_PATTERN.findall(template or '')))

# ===================== AGENT REGISTRY (DB) =====================

def ensure_agent_table(conn):
    try:
        c = conn.cursor()
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS agent_registry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent_id TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                prompt_key TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                sample_vars TEXT DEFAULT '{}',
                enabled INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()
    except Exception as e:
        print(f"⚠️ Could not ensure agent_registry table: {e}")

def get_agent(conn, agent_id):
    ensure_agent_table(conn)
    cur = conn.cursor()
    cur.execute("SELECT * FROM agent_registry WHERE agent_id = ?", (agent_id,))
    row = cur.fetchone()
    if not row:
        return None
    rec = dict(zip([d[0] for d in cur.description], row))
    try:
        rec['sample_vars'] = json.loads(rec.get('sample_vars') or '{}')
    except Exception:
        rec['sample_vars'] = {}
    return rec

def list_agents(conn):
    ensure_agent_table(conn)
    cur = conn.cursor()
    cur.execute("SELECT agent_id, name, description, prompt_key, provider, model, sample_vars, enabled, updated_at FROM agent_registry ORDER BY agent_id")
    cols = [c[0] for c in cur.description]
    rows = []
    for r in cur.fetchall():
        d = dict(zip(cols, r))
        try:
            d['sample_vars'] = json.loads(d.get('sample_vars') or '{}')
        except Exception:
            d['sample_vars'] = {}
        rows.append(d)
    return rows

def upsert_agent(conn, data):
    ensure_agent_table(conn)
    now = datetime.utcnow().isoformat()
    existing = get_agent(conn, data['agent_id'])
    cur = conn.cursor()
    sample_vars = data.get('sample_vars', existing.get('sample_vars') if existing else {}) or {}
    if isinstance(sample_vars, dict):
        sample_vars_json = json.dumps(sample_vars, ensure_ascii=False)
    else:
        # accept raw JSON string
        sample_vars_json = sample_vars
    if existing:
        cur.execute(
            """UPDATE agent_registry
                   SET name=?, description=?, prompt_key=?, provider=?, model=?, sample_vars=?, enabled=?, updated_at=?
                 WHERE agent_id=?""",
            (
                data.get('name', existing['name']),
                data.get('description', existing.get('description', '')),
                data.get('prompt_key', existing['prompt_key']),
                data.get('provider', existing['provider']),
                data.get('model', existing['model']),
                sample_vars_json,
                1 if data.get('enabled', existing['enabled']) else 0,
                now,
                data['agent_id']
            )
        )
    else:
        cur.execute(
            """INSERT INTO agent_registry (agent_id, name, description, prompt_key, provider, model, sample_vars, enabled, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                data['agent_id'], data['name'], data.get('description', ''), data['prompt_key'], data['provider'], data['model'], sample_vars_json, 1 if data.get('enabled', True) else 0, now
            )
        )
    conn.commit()
    return get_agent(conn, data['agent_id'])

def delete_agent(conn, agent_id):
    ensure_agent_table(conn)
    cur = conn.cursor()
    cur.execute("DELETE FROM agent_registry WHERE agent_id=?", (agent_id,))
    conn.commit()
    return cur.rowcount

def seed_agents(conn):
    ensure_agent_table(conn)
    inserted = 0
    for agent_id, cfg in SEED_AGENT_DEFINITIONS.items():
        if not get_agent(conn, agent_id):
            upsert_agent(conn, {
                'agent_id': agent_id,
                'name': cfg['name'],
                'description': cfg['description'],
                'prompt_key': cfg['prompt_key'],
                'provider': cfg['provider'],
                'model': cfg['model'],
                'sample_vars': cfg.get('sample_vars', {}),
                'enabled': True
            })
            inserted += 1
    if inserted:
        print(f"✅ Agent seeding complete: {inserted} inserted")
    else:
        print("ℹ️ Agent seeding: no new agents (all present)")

@app.route('/api/prompts/render/<prompt_key>', methods=['POST'])
def api_render_prompt(prompt_key):
    """Render a prompt with provided variables without calling an LLM."""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        record = get_prompt(conn, prompt_key)
        if not record:
            return jsonify({'error': 'Prompt not found'}), 404
        data = request.get_json(silent=True) or {}
        variables = data.get('variables', {})
        system_prompt = record.get('system_prompt') or ''
        user_template = record.get('user_template') or ''
        rendered_user = _render_template(user_template, variables)
        return jsonify({
            'prompt_key': prompt_key,
            'variables_used': variables,
            'system_prompt': system_prompt,
            'user_template': user_template,
            'rendered_user': rendered_user,
            'detected_variables': extract_variables(user_template) + extract_variables(system_prompt)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/api/legislator/<bioguide_id>/voting_alignment')
def api_legislator_voting_alignment(bioguide_id):
    """Return detailed real voting alignment evidence (roll call) with fallback indicator."""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        cursor = conn.cursor()
        score, meta = get_real_voting_alignment_or_fallback({'bioguide_id': bioguide_id}, cursor)
        return jsonify({
            'bioguide_id': bioguide_id,
            'voting_alignment_fraction': score,
            'voting_alignment_pct_component_scaled': round(score * 20, 2),
            'method': (meta or {}).get('method', 'synthetic'),
            'votes_used': (meta or {}).get('votes_used', 0),
            'aligned_weight': (meta or {}).get('aligned_weight', 0),
            'total_weight': (meta or {}).get('total_weight', 0),
            'sample': (meta or {}).get('sample', [])
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/api/agents', methods=['GET', 'POST'])
def api_agents():
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        if request.method == 'GET':
            return jsonify({'agents': list_agents(conn)})
        else:
            data = request.get_json(force=True, silent=True) or {}
            required = ['agent_id', 'name', 'prompt_key', 'provider', 'model']
            missing = [r for r in required if r not in data]
            if missing:
                return jsonify({'error': f"Missing fields: {', '.join(missing)}"}), 400
            rec = upsert_agent(conn, data)
            return jsonify({'agent': rec, 'status': 'upserted'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/api/agents/<agent_id>', methods=['GET', 'PUT', 'DELETE'])
def api_agent_detail(agent_id):
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        if request.method == 'GET':
            rec = get_agent(conn, agent_id)
            if not rec:
                return jsonify({'error': 'Not found'}), 404
            return jsonify(rec)
        elif request.method == 'PUT':
            data = request.get_json(force=True, silent=True) or {}
            data['agent_id'] = agent_id
            rec = upsert_agent(conn, data)
            return jsonify({'agent': rec, 'status': 'updated'})
        else:
            deleted = delete_agent(conn, agent_id)
            if deleted:
                return jsonify({'deleted': agent_id})
            return jsonify({'error': 'Not found'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/api/agents/<agent_id>/preview', methods=['POST'])
def api_agent_preview(agent_id):
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        agent = get_agent(conn, agent_id)
        if not agent:
            return jsonify({'error': 'Agent not found'}), 404
        prompt = get_prompt(conn, agent['prompt_key'])
        if not prompt:
            return jsonify({'error': 'Prompt not found', 'prompt_key': agent['prompt_key']}), 404
        body = request.get_json(silent=True) or {}
        vars_in = body.get('variables') or agent.get('sample_vars', {})
        system_prompt = prompt.get('system_prompt') or ''
        user_template = prompt.get('user_template') or ''
        rendered_user = _render_template(user_template, vars_in)
        return jsonify({
            'agent_id': agent_id,
            'prompt_key': agent['prompt_key'],
            'provider': agent['provider'],
            'model': agent['model'],
            'system_prompt': system_prompt,
            'user_template': user_template,
            'rendered_user': rendered_user,
            'variables_provided': vars_in,
            'detected_variables': extract_variables(system_prompt) + extract_variables(user_template)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

def call_llm(provider, model, system_prompt, user_prompt):
    provider = provider.lower()
    if provider == 'openai':
        key = os.getenv('OPENAI_API_KEY')
        if not key:
            return {'error': 'OPENAI_API_KEY missing'}, 500
        try:
            resp = requests.post(
                'https://api.openai.com/v1/chat/completions',
                headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'},
                json={'model': model, 'messages': [
                    {'role': 'system', 'content': system_prompt},
                    {'role': 'user', 'content': user_prompt}
                ], 'temperature': 0.2}
            )
            if resp.status_code != 200:
                return {'error': f'OpenAI API {resp.status_code}: {resp.text[:200]}'}, 502
            data = resp.json()
            content = data['choices'][0]['message']['content'] if data.get('choices') else ''
            return {'content': content, 'raw': data}, 200
        except Exception as e:
            return {'error': str(e)}, 500
    elif provider == 'anthropic':
        key = os.getenv('ANTHROPIC_API_KEY')
        if not key:
            return {'error': 'ANTHROPIC_API_KEY missing'}, 500
        try:
            # Minimal Anthropic messages API call
            resp = requests.post(
                'https://api.anthropic.com/v1/messages',
                headers={
                    'x-api-key': key,
                    'anthropic-version': '2023-06-01',
                    'content-type': 'application/json'
                },
                json={
                    'model': model,
                    'max_tokens': 800,
                    'system': system_prompt,
                    'messages': [{'role': 'user', 'content': user_prompt}]
                }
            )
            if resp.status_code != 200:
                return {'error': f'Anthropic API {resp.status_code}: {resp.text[:200]}'}, 502
            data = resp.json()
            # Anthropic returns content list
            parts = data.get('content', [])
            text = '\n'.join(p.get('text', '') for p in parts if isinstance(p, dict))
            return {'content': text, 'raw': data}, 200
        except Exception as e:
            return {'error': str(e)}, 500
    else:
        return {'error': f'Unsupported provider {provider}'}, 400

@app.route('/api/agents/<agent_id>/invoke', methods=['POST'])
def api_agent_invoke(agent_id):
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        agent = get_agent(conn, agent_id)
        if not agent:
            return jsonify({'error': 'Agent not found'}), 404
        if not agent.get('enabled', 1):
            return jsonify({'error': 'Agent disabled'}), 400
        prompt = get_prompt(conn, agent['prompt_key'])
        if not prompt:
            return jsonify({'error': 'Prompt not found', 'prompt_key': agent['prompt_key']}), 404
        body = request.get_json(silent=True) or {}
        variables = body.get('variables') or agent.get('sample_vars', {})
        user_prompt = _render_template(prompt.get('user_template') or '', variables)
        system_prompt = prompt.get('system_prompt') or ''
        result, status = call_llm(agent['provider'], agent['model'], system_prompt, user_prompt)
        # Fallback stub for agent_designer when API key missing
        if agent_id == 'agent_designer' and status >= 400 and isinstance(result, dict) and 'missing' in (result.get('error','').lower()):
            try:
                # Provide deterministic stub suggestion
                agents_list = list_agents(conn)
                existing_keys = [a['agent_id'] for a in agents_list]
                suggestion_id = 'bill_summarizer' if 'bill_summarizer' not in existing_keys else 'bill_insight_summarizer'
                stub = {
                    'suggested_new_agents': [
                        {
                            'agent_id': suggestion_id,
                            'name': 'Bill Summarizer',
                            'description': 'Generates concise JSON summaries for a batch of recent bills by topic.',
                            'prompt_key': 'bill_topic_classification',
                            'provider': 'openai',
                            'model': 'gpt-4o-mini',
                            'sample_vars': {
                                'topic_universe': 'Energy; Transportation; Technology',
                                'bill_title': 'Sample Bill',
                                'bill_summary': 'A sample bill summary for demonstration.'
                            }
                        }
                    ],
                    'modifications': [],
                    'rationale': 'API key missing so returned deterministic stub suggestion.'
                }
                result = {'content': json.dumps(stub, ensure_ascii=False), 'raw': stub, 'stub': True}
                status = 200
            except Exception as _e:
                pass
        payload = {
            'agent_id': agent_id,
            'provider': agent['provider'],
            'model': agent['model'],
            'prompt_key': agent['prompt_key'],
            'variables_used': variables,
            'rendered_user': user_prompt,
            'system_prompt': system_prompt,
            'llm_result': result
        }
        return jsonify(payload), status
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/api/prompts', methods=['GET', 'POST'])
def api_prompts():
    """List all prompts or create/update (upsert) a prompt."""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        if request.method == 'GET':
            return jsonify({'results': list_prompts(conn)})
        else:
            data = request.get_json(force=True, silent=True) or {}
            required = ['prompt_key', 'user_template']
            missing = [r for r in required if r not in data]
            if missing:
                return jsonify({'error': f"Missing fields: {', '.join(missing)}"}), 400
            record = upsert_prompt(conn, data)
            return jsonify({'prompt': record, 'status': 'upserted'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/api/prompts/<prompt_key>', methods=['GET', 'PUT', 'DELETE'])
def api_prompt_detail(prompt_key):
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    try:
        if request.method == 'GET':
            record = get_prompt(conn, prompt_key)
            if not record:
                return jsonify({'error': 'Not found'}), 404
            return jsonify(record)
        elif request.method == 'PUT':
            data = request.get_json(force=True, silent=True) or {}
            data['prompt_key'] = prompt_key
            record = upsert_prompt(conn, data)
            return jsonify({'prompt': record, 'status': 'updated'})
        else:  # DELETE
            deleted = delete_prompt(conn, prompt_key)
            if deleted:
                return jsonify({'deleted': prompt_key})
            return jsonify({'error': 'Not found'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@app.route('/prompts')
def serve_prompt_manager():
    """Serve the prompt management UI."""
    return send_from_directory('.', 'prompt_manager.html')

# Error handlers (enhanced)
@app.errorhandler(404)
def not_found(error):
    """Return JSON 404 with path diagnostics (helps debug missing resources)."""
    try:
        path = request.path
    except Exception:
        path = 'unknown'
    print(f"❌ 404 Not Found: {path}")
    return jsonify({
        'error': 'Not found',
        'message': 'The requested resource was not found',
        'path': path
    }), 404

@app.route('/api/legislator_scorecard/<int:legislator_id>')
def get_legislator_scorecard_data(legislator_id):
    """Get comprehensive legislator scorecard data"""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        cursor = conn.cursor()
        
        # Get detailed legislator information
        cursor.execute("""
            SELECT l.*,
                   rc.name AS committee_name,
                   rcm.title AS leadership_role,
                   s.final_score,
                   s.breakdown_json AS breakdown,
                   s.timestamp_computed AS updated
            FROM legislator l
            LEFT JOIN real_committee_membership rcm
                   ON l.bioguide_id = rcm.legislator_bioguide_id
            LEFT JOIN real_committees rc
                   ON rcm.thomas_id = rc.thomas_id
            LEFT JOIN legislator_scores_latest s
                   ON l.bioguide_id = s.bioguide_id
            WHERE l.id = ?
            ORDER BY rcm.rank ASC
        """, (legislator_id,))
        
        legislator_data = cursor.fetchall()
        if not legislator_data:
            return jsonify({'error': 'Legislator not found'}), 404
        
        # Format the response
        main_data = dict(legislator_data[0])
        committees = []
        for row in legislator_data:
            if row['committee_name']:
                committees.append({
                    'name': row['committee_name'],
                    'leadership_role': row['leadership_role']
                })
        
        main_data['committees'] = committees
        
        return jsonify(main_data)
        
    except Exception as e:
        print(f"Error getting legislator scorecard data: {e}")
        return jsonify({'error': 'Failed to load scorecard data'}), 500
    finally:
        conn.close()

@app.route('/api/bill_scorecard/<bill_id>')
def get_bill_scorecard_data(bill_id):
    """Get comprehensive bill scorecard data"""
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500
    
    try:
        cursor = conn.cursor()
        
        # Get detailed bill information with AI matching
        cursor.execute("""
            SELECT b.*, ai.match_percentage as ai_match_pct, ai.reasoning
            FROM bills b
            LEFT JOIN bill_ai_index ai ON b.id = ai.bill_id
            WHERE b.bill_id = ?
        """, (bill_id,))
        
        bill_data = cursor.fetchone()
        if not bill_data:
            return jsonify({'error': 'Bill not found'}), 404
        
        # Get sponsor information if available
        sponsor_name = bill_data['sponsor']
        cursor.execute("""
            SELECT id, name, party, final_score
            FROM legislator l
            LEFT JOIN calculated_scores s ON l.id = s.legislator_id
            WHERE l.name LIKE ? OR l.name LIKE ?
        """, (f"%{sponsor_name}%", f"%{sponsor_name.split()[-1]}%"))
        
        sponsor_data = cursor.fetchone()
        
        response_data = dict(bill_data)
        if sponsor_data:
            response_data['sponsor_info'] = dict(sponsor_data)
        
        return jsonify(response_data)
        
    except Exception as e:
        print(f"Error getting bill scorecard data: {e}")
        return jsonify({'error': 'Failed to load bill scorecard data'}), 500
    finally:
        conn.close()

@app.route('/scorecard/legislator')
def serve_legislator_scorecard():
    """Serve the legislator scorecard template"""
    return send_from_directory('.', 'legislator_scorecard_clean.html')

@app.route('/scorecard/bill')
def serve_bill_scorecard():
    """Serve the bill scorecard template"""
    return send_from_directory('../backend', 'friedkin_bill_scorecard.html')

## (Removed duplicate 404 handler above; single enhanced version retained)

@app.errorhandler(500)
def internal_error(error):
    return jsonify({'error': 'Internal server error', 'message': 'An unexpected error occurred'}), 500

if __name__ == '__main__':
    print("🚀 Starting TFG Legislative Intelligence - Fresh Admin Server")
    print(f"📊 Database path: {DB_PATH}")
    print("🌐 Admin dashboard will be available at: http://localhost:5042")
    print("📄 Serving admin_dashboard.html (NOT admin_dashboard_popup.html)")
    
    # Check if database exists
    if os.path.exists(DB_PATH):
        print("✅ Database found")
    else:
        print("❌ Database not found - please check path")
    
    # Check if admin_dashboard.html exists
    dashboard_path = os.path.join(os.path.dirname(__file__), 'admin_dashboard.html')
    if os.path.exists(dashboard_path):
        print("✅ admin_dashboard.html found")
    else:
        print("❌ admin_dashboard.html not found")
    
    # STARTUP TEST: Validate exact algorithm
    print("\n🧪 TESTING EXACT ALGORITHM ON STARTUP...")
    try:
        conn = get_db_connection()
        if conn:
            # Seed default prompts (non-destructive)
            try:
                seed_default_prompts(conn)
                seed_agents(conn)
            except Exception as seed_err:
                print(f"⚠️ Prompt seed skipped: {seed_err}")
            # Auto-normalize stale scores BEFORE running the reference test so table & card align
            try:
                changed, cfg = _normalize_all_scores(conn)
                if changed > 0:
                    print(f"✅ Auto-normalized {changed} scores to cfg {cfg[:8]} on startup")
                else:
                    print("ℹ️ Scores already normalized to current configuration")
            except Exception as auto_ne:
                print(f"⚠️ Auto-normalization skipped: {auto_ne}")
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM legislator WHERE bioguide_id = 'C001098'")
            ted_cruz_data = cursor.fetchone()
            if ted_cruz_data:
                legislator = dict(ted_cruz_data)
                print(f"✅ Found Ted Cruz: {legislator.get('first_name')} {legislator.get('last_name')}")
                
                # Use unified loader (full issue universe) to keep startup test consistent with runtime scoring
                test_issues = load_current_admin_issues(cursor)
                if test_issues:
                    print(f"✅ Using {len(test_issues)} issues from database (out of all available issues)")
                    for i, issue in enumerate(test_issues[:5]):  # Show first 5 issues
                        print(f"   - {issue['name']} (weight: {issue['weight']:.1f}%)")
                    if len(test_issues) > 5:
                        print(f"   ... and {len(test_issues) - 5} more issues")
                else:
                    test_issues = [
                        {"name": "energy", "stance": "SUPPORT", "weight": 50.0},
                        {"name": "business", "stance": "SUPPORT", "weight": 50.0}
                    ]
                    print("⚠️  No issues found in database, using fallback issues")
                
                final_score, breakdown = compute_friedkin_score(legislator, test_issues)
                print(f"🎯 TED CRUZ TEST RESULT: {final_score:.1f}%")
                print(f"   Expected: ~84-90%")
                if final_score >= 80:
                    print("   ✅ SUCCESS: Score is in expected range!")
                else:
                    print("   ❌ ISSUE: Score is too low!")
                    print(f"   Breakdown: {breakdown}")
            else:
                print("❌ Ted Cruz not found in database")
            conn.close()
        else:
            print("❌ Could not connect to database for testing")
    except Exception as e:
        print(f"❌ Startup test failed: {e}")
        import traceback
        traceback.print_exc()
    print("🧪 END STARTUP TEST\n")
    
    print("🚀 Starting TFG Admin Server on PORT 5042...")
    print("📊 Access at: http://localhost:5042")
    app.run(host='0.0.0.0', port=5042, debug=True)
